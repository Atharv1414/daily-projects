#include "rte/binary_trie.hpp"

#include <algorithm>

namespace rte {

namespace {

constexpr unsigned bit_at(Addr addr, int depth) noexcept {
    return static_cast<unsigned>((addr >> (31 - depth)) & 1U);
}

}  // namespace

BinaryTrie::BinaryTrie() { nodes_.emplace_back(); }

std::int32_t BinaryTrie::allocate() {
    if (!free_.empty()) {
        const auto index = free_.back();
        free_.pop_back();
        nodes_[static_cast<std::size_t>(index)] = Node{};
        return index;
    }
    nodes_.emplace_back();
    return static_cast<std::int32_t>(nodes_.size() - 1);
}

bool BinaryTrie::insert(const Prefix& prefix, NextHopIndex next_hop) {
    std::int32_t index = 0;
    for (int depth = 0; depth < prefix.length; ++depth) {
        const auto bit = bit_at(prefix.network, depth);
        auto child = nodes_[static_cast<std::size_t>(index)].child[bit];
        if (child < 0) {
            child = allocate();  // may reallocate nodes_: re-index afterwards
            nodes_[static_cast<std::size_t>(index)].child[bit] = child;
        }
        index = child;
    }
    auto& n = nodes_[static_cast<std::size_t>(index)];
    const bool added = !n.has_route;
    n.has_route = true;
    n.next_hop = next_hop;
    if (added) {
        ++routes_;
    }
    return added;
}

bool BinaryTrie::erase(const Prefix& prefix) {
    std::vector<std::int32_t> path;
    path.reserve(static_cast<std::size_t>(prefix.length) + 1);
    std::int32_t index = 0;
    path.push_back(index);
    for (int depth = 0; depth < prefix.length; ++depth) {
        index = node(index).child[bit_at(prefix.network, depth)];
        if (index < 0) {
            return false;
        }
        path.push_back(index);
    }
    auto& target = nodes_[static_cast<std::size_t>(index)];
    if (!target.has_route) {
        return false;
    }
    target.has_route = false;
    target.next_hop = kNoRoute;
    --routes_;
    // Prune childless, routeless nodes bottom-up (never the root).
    for (std::size_t i = path.size() - 1; i > 0; --i) {
        const auto current = path[i];
        if (node(current).has_route || has_children(current)) {
            break;
        }
        auto& parent = nodes_[static_cast<std::size_t>(path[i - 1])];
        const auto bit = bit_at(prefix.network, static_cast<int>(i) - 1);
        parent.child[bit] = -1;
        free_.push_back(current);
    }
    return true;
}

NextHopIndex BinaryTrie::lookup(Addr addr) const noexcept {
    const auto match = longest_match(addr, 32);
    return match ? match->next_hop : kNoRoute;
}

std::optional<BinaryTrie::Match> BinaryTrie::longest_match(Addr addr,
                                                           int max_length) const noexcept {
    std::optional<Match> best;
    std::int32_t index = 0;
    for (int depth = 0;; ++depth) {
        const auto& n = node(index);
        if (n.has_route) {
            best = Match{n.next_hop, depth};
        }
        if (depth >= max_length || depth >= 32) {
            break;
        }
        index = n.child[bit_at(addr, depth)];
        if (index < 0) {
            break;
        }
    }
    return best;
}

std::optional<NextHopIndex> BinaryTrie::find(const Prefix& prefix) const noexcept {
    std::int32_t index = 0;
    for (int depth = 0; depth < prefix.length; ++depth) {
        index = node(index).child[bit_at(prefix.network, depth)];
        if (index < 0) {
            return std::nullopt;
        }
    }
    const auto& n = node(index);
    return n.has_route ? std::optional<NextHopIndex>{n.next_hop} : std::nullopt;
}

void LinearTable::insert(const Prefix& prefix, NextHopIndex next_hop) {
    for (auto& e : routes_) {
        if (e.prefix == prefix) {
            e.next_hop = next_hop;
            return;
        }
    }
    routes_.push_back({prefix, next_hop});
}

bool LinearTable::erase(const Prefix& prefix) {
    const auto it = std::find_if(routes_.begin(), routes_.end(),
                                 [&](const Entry& e) { return e.prefix == prefix; });
    if (it == routes_.end()) {
        return false;
    }
    routes_.erase(it);
    return true;
}

NextHopIndex LinearTable::lookup(Addr addr) const noexcept {
    int best_len = -1;
    NextHopIndex best = kNoRoute;
    for (const auto& e : routes_) {
        if (e.prefix.length > best_len && e.prefix.contains(addr)) {
            best_len = e.prefix.length;
            best = e.next_hop;
        }
    }
    return best;
}

}  // namespace rte
