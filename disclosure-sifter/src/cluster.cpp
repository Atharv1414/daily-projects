#include "disclosure/cluster.hpp"

#include <algorithm>
#include <functional>
#include <numeric>
#include <queue>
#include <utility>

namespace disclosure {

std::vector<Group> group_around_leads(std::size_t count, std::span<const Link> links) {
    std::vector<std::vector<Group::Member>> neighbours(count);
    for (const auto& link : links) {
        neighbours[link.a].push_back({link.b, link.similarity});
        neighbours[link.b].push_back({link.a, link.similarity});
    }
    std::vector<bool> placed(count, false);
    const auto open_neighbours = [&](std::uint32_t item) {
        return static_cast<std::size_t>(std::ranges::count_if(
            neighbours[item], [&](const Group::Member& m) { return !placed[m.item]; }));
    };
    // Counts only fall, so an entry is checked again when it reaches the top instead of every
    // time a neighbour is placed.
    using Entry = std::pair<std::size_t, std::uint32_t>;
    const auto worse = [](const Entry& x, const Entry& y) {
        return x.first != y.first ? x.first < y.first : x.second > y.second;
    };
    std::priority_queue<Entry, std::vector<Entry>, decltype(worse)> queue(worse);
    for (std::uint32_t item = 0; item < count; ++item) {
        if (!neighbours[item].empty()) queue.emplace(neighbours[item].size(), item);
    }
    std::vector<Group> groups;
    while (!queue.empty()) {
        const auto [believed, item] = queue.top();
        queue.pop();
        if (placed[item]) continue;
        const auto actual = open_neighbours(item);
        if (actual == 0) continue;
        if (actual != believed) {
            queue.emplace(actual, item);
            continue;
        }
        Group group{item, {}};
        placed[item] = true;
        for (const auto& member : neighbours[item]) {
            if (placed[member.item]) continue;
            placed[member.item] = true;
            group.members.push_back(member);
        }
        std::ranges::sort(group.members, {}, &Group::Member::item);
        groups.push_back(std::move(group));
    }
    return groups;
}

std::vector<std::uint32_t> group_by_chains(std::size_t count, std::span<const Link> links) {
    std::vector<std::uint32_t> parent(count);
    std::iota(parent.begin(), parent.end(), 0U);
    const auto root = [&](std::uint32_t item) {
        while (parent[item] != item) {
            parent[item] = parent[parent[item]];
            item = parent[item];
        }
        return item;
    };
    for (const auto& link : links) {
        const auto a = root(link.a);
        const auto b = root(link.b);
        parent[std::max(a, b)] = std::min(a, b);
    }
    std::vector<std::uint32_t> out(count);
    for (std::uint32_t item = 0; item < count; ++item) out[item] = root(item);
    return out;
}

}  // namespace disclosure
