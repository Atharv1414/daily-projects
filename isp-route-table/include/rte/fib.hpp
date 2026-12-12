#pragma once

#include <atomic>
#include <cstdint>
#include <memory>
#include <mutex>
#include <span>

#include "rte/binary_trie.hpp"
#include "rte/dir24_8.hpp"
#include "rte/rib.hpp"

namespace rte {

struct FibApplyStats {
    std::size_t changes = 0;
    std::size_t entries_written = 0;  ///< DIR-24-8 words written (both copies)
    double apply_us = 0.0;            ///< writer time, including the reader drain
    double drain_us = 0.0;            ///< time spent waiting for old readers
};

/// The forwarding table that packet-processing threads read while the
/// control plane writes.
///
/// It uses the left-right pattern: two DIR-24-8 copies. Readers always use the
/// published copy and never take a lock while looking up. The writer applies
/// a batch to the spare copy, publishes it, waits until no reader still holds
/// the old copy, then replays the same batch onto it. Lookups never see a half
/// applied batch and the writer never copies 64 MB.
class Fib {
  public:
    Fib();

    /// A reader's handle: a reference-counted view of one published copy.
    class View {
      public:
        [[nodiscard]] NextHopIndex lookup(Addr addr) const noexcept { return table_->lookup(addr); }
        [[nodiscard]] std::uint64_t version() const noexcept { return version_; }

      private:
        friend class Fib;
        View(std::shared_ptr<const Dir24_8> table, std::uint64_t version)
            : table_(std::move(table)), version_(version) {}
        std::shared_ptr<const Dir24_8> table_;
        std::uint64_t version_;
    };

    /// Takes a view of the current copy (a short mutex hold for the pointer
    /// copy; hold the view for a batch of lookups, not per packet).
    [[nodiscard]] View acquire() const;

    /// Applies a batch of changes from the RIB. Single writer only.
    FibApplyStats apply(std::span<const FibChange> changes);

    /// Replaces everything (initial load), from the RIB's best paths.
    void load(const Rib& rib);

    [[nodiscard]] std::uint64_t version() const noexcept { return version_.load(); }
    [[nodiscard]] const BinaryTrie& reference() const noexcept { return trie_; }
    [[nodiscard]] std::size_t route_count() const noexcept { return trie_.size(); }
    /// True when both copies hold the same routes (used by tests).
    [[nodiscard]] bool copies_identical() const;

  private:
    void apply_to(Dir24_8& table, std::span<const FibChange> changes, std::size_t& writes);

    BinaryTrie trie_;  ///< writer-owned authoritative copy
    mutable std::mutex publish_mutex_;
    std::shared_ptr<Dir24_8> active_;
    std::shared_ptr<Dir24_8> spare_;
    std::atomic<std::uint64_t> version_{0};
};

}  // namespace rte
