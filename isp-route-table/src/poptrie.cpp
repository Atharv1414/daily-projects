#include "rte/poptrie.hpp"

#include <array>

namespace rte {

namespace {

/// Where a walk of `bits` levels below a trie node ends up.
struct Descent {
    std::int32_t node = -1;  ///< -1 when the trie ran out of branches
    NextHopIndex next_hop = kNoRoute;
};

/// Follows `bits` bits of `path` (most significant first) from `start`,
/// remembering the most specific route passed on the way.
Descent descend(const BinaryTrie& trie, std::int32_t start, NextHopIndex inherited,
                std::uint32_t path, int bits) {
    Descent d{start, inherited};
    for (int b = bits - 1; b >= 0; --b) {
        const auto bit = (path >> b) & 1U;
        const auto next = trie.node(d.node).child[bit];
        if (next < 0) {
            d.node = -1;
            return d;
        }
        d.node = next;
        if (trie.node(next).has_route) {
            d.next_hop = trie.node(next).next_hop;
        }
    }
    return d;
}

}  // namespace

Poptrie Poptrie::build(const BinaryTrie& trie) {
    Poptrie table;
    table.direct_.assign(std::size_t{1} << kDirectBits, kLeafFlag | kNoRoute);
    const NextHopIndex root_nh = trie.node(0).has_route ? trie.node(0).next_hop : kNoRoute;
    for (std::uint32_t d = 0; d < (1U << kDirectBits); ++d) {
        const auto end = descend(trie, 0, root_nh, d, kDirectBits);
        if (end.node >= 0 && trie.has_children(end.node)) {
            const auto slot = static_cast<std::uint32_t>(table.nodes_.size());
            table.nodes_.emplace_back();
            table.build_node(trie, slot, end.node, end.next_hop);
            table.direct_[d] = slot;
        } else {
            table.direct_[d] = kLeafFlag | end.next_hop;
        }
    }
    table.nodes_.shrink_to_fit();
    table.leaves_.shrink_to_fit();
    return table;
}

void Poptrie::build_node(const BinaryTrie& trie, std::uint32_t slot, std::int32_t trie_node,
                         NextHopIndex inherited) {
    std::array<Descent, 64> children{};
    std::array<bool, 64> internal{};
    Node node;
    for (std::uint32_t v = 0; v < 64; ++v) {
        children[v] = descend(trie, trie_node, inherited, v, kStride);
        internal[v] = children[v].node >= 0 && trie.has_children(children[v].node);
        if (internal[v]) {
            node.vector |= std::uint64_t{1} << v;
        }
    }
    // Leaves: one entry per run of equal next hops over the leaf positions.
    node.base0 = static_cast<std::uint32_t>(leaves_.size());
    bool first = true;
    NextHopIndex previous = kNoRoute;
    for (std::uint32_t v = 0; v < 64; ++v) {
        if (internal[v]) {
            continue;
        }
        if (first || children[v].next_hop != previous) {
            node.leafvec |= std::uint64_t{1} << v;
            leaves_.push_back(children[v].next_hop);
            previous = children[v].next_hop;
            first = false;
        }
    }
    // Internal children are contiguous so popcount gives their offset.
    node.base1 = static_cast<std::uint32_t>(nodes_.size());
    const auto internal_count = static_cast<std::size_t>(std::popcount(node.vector));
    nodes_.resize(nodes_.size() + internal_count);
    nodes_[slot] = node;
    std::uint32_t next_slot = node.base1;
    for (std::uint32_t v = 0; v < 64; ++v) {
        if (internal[v]) {
            build_node(trie, next_slot++, children[v].node, children[v].next_hop);
        }
    }
}

}  // namespace rte
