#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

#include "rte/route.hpp"

namespace rte {

/// Unibit (one bit per level) trie. Slow to search (up to 32 dependent memory
/// reads) but simple and exact, so it is the authoritative copy of the FIB:
/// the fast structures are built from it and checked against it.
class BinaryTrie {
  public:
    struct Node {
        std::int32_t child[2] = {-1, -1};
        NextHopIndex next_hop = kNoRoute;
        bool has_route = false;
    };

    struct Match {
        NextHopIndex next_hop = kNoRoute;
        int length = 0;
    };

    BinaryTrie();

    /// Inserts or replaces. Returns true if the prefix was new.
    bool insert(const Prefix& prefix, NextHopIndex next_hop);
    /// Removes the prefix and prunes empty branches. Returns false if absent.
    bool erase(const Prefix& prefix);

    [[nodiscard]] NextHopIndex lookup(Addr addr) const noexcept;
    /// Longest prefix covering addr whose length is <= max_length.
    [[nodiscard]] std::optional<Match> longest_match(Addr addr, int max_length) const noexcept;
    [[nodiscard]] std::optional<NextHopIndex> find(const Prefix& prefix) const noexcept;

    [[nodiscard]] std::size_t size() const noexcept { return routes_; }
    [[nodiscard]] std::size_t node_count() const noexcept { return nodes_.size() - free_.size(); }
    [[nodiscard]] std::size_t memory_bytes() const noexcept {
        return nodes_.capacity() * sizeof(Node) + free_.capacity() * sizeof(std::int32_t);
    }

    [[nodiscard]] const Node& node(std::int32_t index) const noexcept {
        return nodes_[static_cast<std::size_t>(index)];
    }
    [[nodiscard]] bool has_children(std::int32_t index) const noexcept {
        const auto& n = node(index);
        return n.child[0] >= 0 || n.child[1] >= 0;
    }

    /// Visits every route in (address, length) pre-order.
    template <typename F>
    void for_each(F&& visit) const {
        walk(0, 0, 0, visit);
    }

  private:
    template <typename F>
    void walk(std::int32_t index, Addr addr, int depth, F& visit) const {
        const auto& n = node(index);
        if (n.has_route) {
            visit(Prefix{addr, depth}, n.next_hop);
        }
        for (unsigned bit = 0; bit < 2; ++bit) {
            if (n.child[bit] >= 0) {
                const Addr child_addr = addr | (static_cast<Addr>(bit) << (31 - depth));
                walk(n.child[bit], child_addr, depth + 1, visit);
            }
        }
    }

    std::int32_t allocate();

    std::vector<Node> nodes_;
    std::vector<std::int32_t> free_;
    std::size_t routes_ = 0;
};

/// The test oracle: every route in a vector, checked one by one.
class LinearTable {
  public:
    void insert(const Prefix& prefix, NextHopIndex next_hop);
    bool erase(const Prefix& prefix);
    [[nodiscard]] NextHopIndex lookup(Addr addr) const noexcept;
    [[nodiscard]] std::size_t size() const noexcept { return routes_.size(); }

  private:
    struct Entry {
        Prefix prefix;
        NextHopIndex next_hop;
    };
    std::vector<Entry> routes_;
};

}  // namespace rte
