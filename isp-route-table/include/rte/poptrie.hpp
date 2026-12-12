#pragma once

#include <bit>
#include <cstddef>
#include <cstdint>
#include <vector>

#include "rte/binary_trie.hpp"

namespace rte {

/// Poptrie (Asai and Ohara, SIGCOMM 2015): a multibit trie with a 6-bit
/// stride whose children and leaves are stored contiguously and found with a
/// population count over a 64-bit bitmap, plus a 2^16-entry direct-pointing
/// table for the first 16 bits. Runs of identical leaves are stored once.
///
/// The whole table fits in a few megabytes (DIR-24-8 needs 64 MB), so most of
/// it stays in cache. It is immutable: updates rebuild it from the trie, which
/// is cheap enough to do on every published FIB snapshot.
class Poptrie {
  public:
    static Poptrie build(const BinaryTrie& trie);

    [[nodiscard]] NextHopIndex lookup(Addr addr) const noexcept {
        const auto direct = direct_[addr >> kDirectBits];
        if ((direct & kLeafFlag) != 0) {
            return static_cast<NextHopIndex>(direct & 0xFFFFU);
        }
        const std::uint64_t key = static_cast<std::uint64_t>(addr) << 32;
        int offset = kDirectBits;
        const Node* node = &nodes_[direct];
        unsigned chunk = extract(key, offset);
        while (((node->vector >> chunk) & 1U) != 0) {
            const auto rank = std::popcount(node->vector & below_or_at(chunk));
            node = &nodes_[node->base1 + static_cast<std::uint32_t>(rank) - 1];
            offset += kStride;
            chunk = extract(key, offset);
        }
        const auto rank = std::popcount(node->leafvec & below_or_at(chunk));
        return leaves_[node->base0 + static_cast<std::uint32_t>(rank) - 1];
    }

    [[nodiscard]] std::size_t memory_bytes() const noexcept {
        return direct_.capacity() * sizeof(std::uint32_t) + nodes_.capacity() * sizeof(Node) +
               leaves_.capacity() * sizeof(NextHopIndex);
    }
    [[nodiscard]] std::size_t node_count() const noexcept { return nodes_.size(); }
    [[nodiscard]] std::size_t leaf_count() const noexcept { return leaves_.size(); }

    static constexpr int kDirectBits = 16;
    static constexpr int kStride = 6;

  private:
    struct Node {
        std::uint64_t vector = 0;   ///< bit v set: child v is an internal node
        std::uint64_t leafvec = 0;  ///< bit v set: a new run of leaves starts at v
        std::uint32_t base0 = 0;    ///< first leaf
        std::uint32_t base1 = 0;    ///< first internal child
    };
    static constexpr std::uint32_t kLeafFlag = 1U << 31;

    static constexpr unsigned extract(std::uint64_t key, int offset) noexcept {
        return static_cast<unsigned>((key >> (64 - offset - kStride)) & 63U);
    }
    /// Mask of bits 0..v inclusive (wraps to all ones for v = 63).
    static constexpr std::uint64_t below_or_at(unsigned v) noexcept {
        return (std::uint64_t{2} << v) - 1U;
    }

    void build_node(const BinaryTrie& trie, std::uint32_t slot, std::int32_t trie_node,
                    NextHopIndex inherited);

    std::vector<std::uint32_t> direct_;
    std::vector<Node> nodes_;
    std::vector<NextHopIndex> leaves_;
};

}  // namespace rte
