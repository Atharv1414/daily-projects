#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "rte/binary_trie.hpp"

namespace rte {

/// DIR-24-8-BASIC (Gupta, Lin and McKeown, INFOCOM 1998): one 2^24-entry table
/// indexed by the top 24 address bits, plus 256-entry second-level groups for
/// the rare /25-/32 routes. A lookup is one or two memory reads.
///
/// Each entry also records the length of the prefix that wrote it. That lets
/// inserts and deletes touch only the entries a prefix owns, instead of
/// rebuilding 16M entries: an insert overwrites entries written by shorter
/// prefixes, and a delete hands its entries back to the covering prefix.
class Dir24_8 {
  public:
    Dir24_8();

    /// Applies an insert or replacement. `reference` must already contain it.
    /// Returns false if no second-level group is free.
    bool insert(const Prefix& prefix, NextHopIndex next_hop);
    /// Applies a delete. `reference` must already have the prefix removed: it
    /// supplies the covering route that takes the entries back.
    void erase(const Prefix& prefix, const BinaryTrie& reference);

    [[nodiscard]] NextHopIndex lookup(Addr addr) const noexcept {
        auto entry = tbl24_[addr >> 8];
        if ((entry & kGroupFlag) != 0) {
            entry = tbl8_[(static_cast<std::size_t>(entry & kValueMask) << 8) | (addr & 0xFFU)];
        }
        return static_cast<NextHopIndex>(entry & kValueMask);
    }

    /// Builds from scratch by inserting shortest prefixes first.
    static Dir24_8 build(const BinaryTrie& trie);

    [[nodiscard]] std::size_t memory_bytes() const noexcept;
    [[nodiscard]] std::size_t groups_in_use() const noexcept {
        return tbl8_.size() / 256 - free_groups_.size();
    }
    /// Entries written by the last insert/erase (for update-cost statistics).
    [[nodiscard]] std::size_t last_write_count() const noexcept { return last_writes_; }

    friend bool operator==(const Dir24_8& a, const Dir24_8& b) noexcept;

    static constexpr std::size_t kMaxGroups = 1U << 15;

  private:
    static constexpr std::uint32_t kGroupFlag = 1U << 31;
    static constexpr std::uint32_t kValueMask = 0xFFFFU;
    static constexpr int kDepthShift = 16;

    static constexpr std::uint32_t encode(NextHopIndex nh, int depth) noexcept {
        return (static_cast<std::uint32_t>(depth) << kDepthShift) | nh;
    }
    static constexpr int depth_of(std::uint32_t entry) noexcept {
        return static_cast<int>((entry >> kDepthShift) & 0x3FU);
    }

    std::uint32_t allocate_group(std::uint32_t fill);
    void maybe_collapse(std::size_t slot);

    std::vector<std::uint32_t> tbl24_;
    std::vector<std::uint32_t> tbl8_;
    std::vector<std::uint32_t> free_groups_;
    std::size_t last_writes_ = 0;
};

}  // namespace rte
