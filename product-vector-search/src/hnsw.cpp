#include "pvs/hnsw.hpp"

#include <cmath>
#include <stdexcept>

#include "pvs/parallel.hpp"
#include "pvs/rng.hpp"

namespace pvs {

namespace {

void check(const HnswParams& params) {
    if (params.max_links < 2 || params.max_links > 256) {
        throw std::invalid_argument("max_links must be between 2 and 256");
    }
    if (params.build_breadth < params.max_links) {
        throw std::invalid_argument("build_breadth must be at least max_links");
    }
}

}  // namespace

HnswGraph::HnswGraph(HnswParams params)
    : stripes_(std::make_unique<std::array<std::mutex, kStripes>>()),
      entry_mutex_(std::make_unique<std::mutex>()) {
    check(params);
    data_.params = params;
}

HnswGraph::HnswGraph(GraphData data)
    : data_(std::move(data)),
      stripes_(std::make_unique<std::array<std::mutex, kStripes>>()),
      entry_mutex_(std::make_unique<std::mutex>()) {
    check(data_.params);
    const auto require = [](bool ok) {
        if (!ok) {
            throw std::invalid_argument("graph data is inconsistent");
        }
    };
    const std::size_t nodes = data_.levels.size();
    require(data_.linked.size() == nodes && data_.upper.size() == nodes);
    require(data_.ground.size() == nodes * (capacity(0) + 1));
    bool any_linked = false;
    for (NodeId id = 0; id < nodes; ++id) {
        const unsigned top = data_.levels[id];
        require(top <= kMaxLevel);
        require(data_.upper[id].size() == std::size_t{top} * (capacity(1) + 1));
        any_linked = any_linked || linked(id);
        for (unsigned level = 0; level <= top; ++level) {
            require(*slot(id, level) <= capacity(level));
            for (const NodeId next : links(id, level)) {
                require(next < nodes && linked(next) && data_.levels[next] >= level);
            }
        }
    }
    require(any_linked ? data_.entry < nodes && linked(data_.entry) : data_.entry == kNone);
}

NodeId* HnswGraph::slot(NodeId id, unsigned level) noexcept {
    if (level == 0) {
        return data_.ground.data() + std::size_t{id} * (capacity(0) + 1);
    }
    return data_.upper[id].data() + std::size_t{level - 1} * (capacity(1) + 1);
}

std::span<const NodeId> HnswGraph::links(NodeId id, unsigned level) const noexcept {
    const NodeId* at = level == 0
                           ? data_.ground.data() + std::size_t{id} * (capacity(0) + 1)
                           : data_.upper[id].data() + std::size_t{level - 1} * (capacity(1) + 1);
    return {at + 1, *at};
}

std::size_t HnswGraph::memory_bytes() const noexcept {
    std::size_t total = data_.levels.size() + data_.linked.size() +
                        data_.ground.size() * sizeof(NodeId) +
                        data_.upper.size() * sizeof(std::vector<NodeId>);
    for (const auto& links : data_.upper) {
        total += links.size() * sizeof(NodeId);
    }
    return total;
}

std::uint8_t HnswGraph::level_for(NodeId id) const noexcept {
    // Hashing the slot instead of drawing from a stream gives a node the same level whatever order
    // threads insert in.
    const double u =
        1.0 - static_cast<double>(mix64(data_.params.seed ^ mix64(id)) >> 11U) * 0x1.0p-53;
    const double level = -std::log(u) / std::log(static_cast<double>(data_.params.max_links));
    return static_cast<std::uint8_t>(std::min(level, static_cast<double>(kMaxLevel)));
}

void HnswGraph::grow(std::size_t nodes) {
    const std::size_t before = size();
    if (nodes <= before) {
        return;
    }
    data_.levels.resize(nodes);
    data_.linked.resize(nodes, 0);
    data_.ground.resize(nodes * (capacity(0) + 1), 0);
    data_.upper.resize(nodes);
    for (std::size_t i = before; i < nodes; ++i) {
        const auto id = static_cast<NodeId>(i);
        data_.levels[id] = level_for(id);
        data_.upper[id].assign(std::size_t{data_.levels[id]} * (capacity(1) + 1), 0);
    }
}

void HnswGraph::write_links(NodeId id, unsigned level, std::span<const NodeId> links) noexcept {
    NodeId* at = slot(id, level);
    *at = static_cast<NodeId>(links.size());
    std::copy(links.begin(), links.end(), at + 1);
}

std::vector<NodeId> HnswGraph::choose(const VectorSet& vectors,
                                      std::span<const Neighbour> nearest_first,
                                      std::size_t limit) const {
    // Keep a candidate only if it is nearer to the node than to every link already kept. Links then
    // spread out in different directions, including across gaps between product styles.
    std::vector<NodeId> kept;
    kept.reserve(limit);
    for (const Neighbour& candidate : nearest_first) {
        if (kept.size() == limit) {
            break;
        }
        const bool covered = std::any_of(kept.begin(), kept.end(), [&](NodeId other) {
            return squared_l2(vectors.row(candidate.id), vectors.row(other), vectors.dim()) <
                   candidate.distance;
        });
        if (!covered) {
            kept.push_back(candidate.id);
        }
    }
    return kept;
}

void HnswGraph::connect(const VectorSet& vectors, NodeId from, NodeId to, unsigned level) {
    const std::scoped_lock lock(stripe(from));
    const auto current = links(from, level);
    if (from == to || std::find(current.begin(), current.end(), to) != current.end()) {
        return;
    }
    if (current.size() < capacity(level)) {
        NodeId* at = slot(from, level);
        ++*at;
        at[*at] = to;
        return;
    }
    std::vector<Neighbour> candidates;
    candidates.reserve(current.size() + 1);
    const auto add = [&](NodeId id) {
        candidates.push_back({squared_l2(vectors.row(from), vectors.row(id), vectors.dim()), id});
    };
    std::for_each(current.begin(), current.end(), add);
    add(to);
    std::sort(candidates.begin(), candidates.end());
    write_links(from, level, choose(vectors, candidates, capacity(level)));
}

void HnswGraph::link(const VectorSet& vectors, NodeId id, SearchScratch& scratch) {
    const unsigned top = data_.levels[id];
    std::unique_lock entry_lock(*entry_mutex_);
    data_.linked[id] = 1;
    if (data_.entry == kNone) {
        data_.entry = id;
        return;
    }
    const NodeId entry = data_.entry;
    const unsigned entry_level = data_.levels[entry];
    if (top <= entry_level) {
        entry_lock.unlock();  // otherwise held to the end: this node becomes the new entry point
    }

    const auto score = [&](NodeId other) {
        return squared_l2(vectors.row(id), vectors.row(other), vectors.dim());
    };
    // Other threads may be rewriting these links, so read a copy taken under the node's lock.
    const auto read = [&](NodeId node, unsigned level, unsigned copy) -> std::span<const NodeId> {
        auto& out = scratch.link_copies[copy];
        const std::scoped_lock lock(stripe(node));
        const auto current = links(node, level);
        out.assign(current.begin(), current.end());
        return out;
    };
    const auto anyone_else = [id](NodeId other) { return other != id; };

    SearchCost cost;
    Neighbour at{score(entry), entry};
    for (unsigned level = entry_level; level > top; --level) {
        at = descend(score, read, at, level, cost);
    }
    for (unsigned level = std::min(top, entry_level) + 1; level-- > 0;) {
        explore(score, anyone_else, read, at, level, data_.params.build_breadth,
                Traversal::Navigate, scratch, cost);
        std::vector<Neighbour> nearest = scratch.best;
        if (nearest.empty()) {
            continue;
        }
        std::sort(nearest.begin(), nearest.end());
        at = nearest.front();
        const auto chosen = choose(vectors, nearest, data_.params.max_links);
        {
            const std::scoped_lock lock(stripe(id));
            write_links(id, level, chosen);
        }
        for (const NodeId other : chosen) {
            connect(vectors, other, id, level);
        }
    }
    if (top > entry_level) {
        data_.entry = id;
    }
}

void HnswGraph::build(const VectorSet& vectors, unsigned threads) {
    const std::size_t first = size();
    grow(vectors.size());
    std::vector<SearchScratch> scratch(std::max(1U, threads));
    // A few nodes go in one at a time, so that parallel inserts have a graph to search.
    const std::size_t warm = std::min(size(), first + 256);
    for (std::size_t i = first; i < warm; ++i) {
        link(vectors, static_cast<NodeId>(i), scratch[0]);
    }
    parallel_for(warm, size(), threads, [&](std::size_t i, unsigned worker) {
        link(vectors, static_cast<NodeId>(i), scratch[worker]);
    });
    relink_unreachable(vectors);
}

void HnswGraph::insert(const VectorSet& vectors, NodeId id) {
    if (id > size() || id >= vectors.size() || (id < size() && linked(id))) {
        throw std::invalid_argument("slot is not free");
    }
    grow(std::size_t{id} + 1);
    SearchScratch scratch;
    link(vectors, id, scratch);
    const auto out = links(id, 0);
    const bool has_way_in = std::any_of(out.begin(), out.end(), [&](NodeId other) {
        const auto back = links(other, 0);
        return std::find(back.begin(), back.end(), id) != back.end();
    });
    if (!has_way_in && data_.entry != id) {
        splice(nearest_to(vectors, id, scratch), id);
    }
}

std::size_t HnswGraph::remove_nodes(const VectorSet& vectors, std::span<const NodeId> dead) {
    std::vector<std::uint8_t> doomed(size(), 0);
    for (const NodeId id : dead) {
        if (id >= size() || !linked(id)) {
            throw std::invalid_argument("cannot remove a node that is not in the graph");
        }
        doomed[id] = 1;
    }
    const auto is_doomed = [&doomed](NodeId id) { return doomed[id] != 0; };

    std::size_t repaired = 0;
    std::vector<Neighbour> candidates;
    for (NodeId id = 0; id < size(); ++id) {
        if (!linked(id) || is_doomed(id)) {
            continue;
        }
        bool changed = false;
        for (unsigned level = 0; level <= data_.levels[id]; ++level) {
            const auto view = links(id, level);
            if (std::none_of(view.begin(), view.end(), is_doomed)) {
                continue;
            }
            changed = true;
            const std::vector<NodeId> before(view.begin(), view.end());
            candidates.clear();
            const auto add = [&](NodeId other) {
                if (other != id && !is_doomed(other)) {
                    candidates.push_back(
                        {squared_l2(vectors.row(id), vectors.row(other), vectors.dim()), other});
                }
            };
            for (const NodeId other : before) {
                add(other);
                if (is_doomed(other)) {
                    const auto beyond = links(other, level);
                    std::for_each(beyond.begin(), beyond.end(), add);
                }
            }
            std::sort(candidates.begin(), candidates.end());
            candidates.erase(std::unique(candidates.begin(), candidates.end()), candidates.end());
            const auto chosen = choose(vectors, candidates, capacity(level));
            write_links(id, level, chosen);
            for (const NodeId other : chosen) {
                if (std::find(before.begin(), before.end(), other) == before.end()) {
                    connect(vectors, other, id, level);
                }
            }
        }
        repaired += changed ? 1U : 0U;
    }

    for (const NodeId id : dead) {
        data_.linked[id] = 0;
        for (unsigned level = 0; level <= data_.levels[id]; ++level) {
            write_links(id, level, {});
        }
    }
    if (data_.entry != kNone && is_doomed(data_.entry)) {
        data_.entry = kNone;
        for (NodeId id = 0; id < size(); ++id) {
            if (linked(id) &&
                (data_.entry == kNone || data_.levels[id] > data_.levels[data_.entry])) {
                data_.entry = id;
            }
        }
    }
    relink_unreachable(vectors);
    return repaired;
}

// Puts `id` on the ground level just after `near`. If `near` is full, its last link is handed over:
// near -> last becomes near -> id -> last. Whatever `near` could reach, it still can.
void HnswGraph::splice(NodeId near, NodeId id) noexcept {
    const auto has = [this](NodeId from, NodeId to) {
        const auto view = links(from, 0);
        return std::find(view.begin(), view.end(), to) != view.end();
    };
    if (near == id || has(near, id)) {
        return;
    }
    NodeId* from = slot(near, 0);
    if (*from < capacity(0)) {
        ++*from;
        from[*from] = id;
        return;
    }
    const NodeId moved = from[*from];
    from[*from] = id;
    if (!has(id, moved)) {
        NodeId* to = slot(id, 0);
        *to = std::min(*to + 1, capacity(0));
        to[*to] = moved;
    }
}

NodeId HnswGraph::nearest_to(const VectorSet& vectors, NodeId id, SearchScratch& scratch) const {
    SearchCost cost;
    const auto found = search(
        [&](NodeId other) {
            return squared_l2(vectors.row(id), vectors.row(other), vectors.dim());
        },
        [id](NodeId other) { return other != id; }, 1, Traversal::Navigate, scratch, cost);
    return found.empty() ? data_.entry : found.front().id;
}

void HnswGraph::flood(NodeId from, std::vector<std::uint8_t>& seen) const {
    std::vector<NodeId> stack{from};
    seen[from] = 1;
    while (!stack.empty()) {
        const NodeId id = stack.back();
        stack.pop_back();
        for (const NodeId next : links(id, 0)) {
            if (seen[next] == 0) {
                seen[next] = 1;
                stack.push_back(next);
            }
        }
    }
}

std::vector<NodeId> HnswGraph::unreachable() const {
    std::vector<NodeId> out;
    if (data_.entry == kNone) {
        return out;
    }
    std::vector<std::uint8_t> seen(size(), 0);
    flood(data_.entry, seen);
    for (NodeId id = 0; id < size(); ++id) {
        if (linked(id) && seen[id] == 0) {
            out.push_back(id);
        }
    }
    return out;
}

std::size_t HnswGraph::relink_unreachable(const VectorSet& vectors) {
    const auto lost = unreachable();
    if (lost.empty()) {
        return 0;
    }
    // Linking again gives good links and usually settles it.
    SearchScratch scratch;
    for (const NodeId id : lost) {
        link(vectors, id, scratch);
    }
    // It can't when hundreds of listings share one photo: every distance ties and the same few
    // nodes win every time. Splicing always works. Nodes already reachable stay so, because the
    // only links dropped belong to a node that nothing could reach.
    std::vector<std::uint8_t> seen(size(), 0);
    flood(data_.entry, seen);
    for (NodeId id = 0; id < size(); ++id) {
        if (linked(id) && seen[id] == 0) {
            splice(nearest_to(vectors, id, scratch), id);
            flood(id, seen);
        }
    }
    return lost.size();
}

}  // namespace pvs
