#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <functional>
#include <limits>
#include <memory>
#include <mutex>
#include <span>
#include <vector>

#include "pvs/distance.hpp"

namespace pvs {

struct HnswParams {
    std::uint32_t max_links = 16;       ///< links per node above level 0; level 0 holds twice this
    std::uint32_t build_breadth = 200;  ///< candidates considered when a node is linked
    std::uint64_t seed = 7;             ///< decides node levels
};

struct Neighbour {
    float distance = 0.0F;
    NodeId id = 0;

    /// Ties break on id, so results never depend on heap order.
    friend auto operator<=>(const Neighbour&, const Neighbour&) = default;
};

/// How a filtered search moves through the graph.
enum class Traversal : std::uint8_t {
    Navigate,  ///< score every neighbour, keep only the accepted ones as results
    TwoHop,    ///< score accepted nodes only, reaching through rejected ones to their neighbours
};

struct SearchCost {
    std::uint64_t distances = 0;
    std::uint64_t expanded = 0;
};

/// Reusable per-thread working memory. Visited marks are cleared by bumping an epoch.
class SearchScratch {
  public:
    void begin(std::size_t nodes) {
        if (marks_.size() < nodes) {
            marks_.resize(nodes, 0);
        }
        if (++epoch_ == 0) {
            std::fill(marks_.begin(), marks_.end(), 0U);
            epoch_ = 1;
        }
        frontier.clear();
        best.clear();
    }
    [[nodiscard]] bool seen(NodeId id) const noexcept { return marks_[id] == epoch_; }
    /// Marks `id`; returns true the first time.
    bool visit(NodeId id) noexcept {
        if (marks_[id] == epoch_) {
            return false;
        }
        marks_[id] = epoch_;
        return true;
    }

    std::vector<Neighbour> frontier;  ///< min-heap of nodes to expand
    std::vector<Neighbour> best;      ///< max-heap of the best accepted nodes so far
    std::array<std::vector<NodeId>, 2> link_copies;

  private:
    std::vector<std::uint32_t> marks_;
    std::uint32_t epoch_ = 0;
};

/// Everything needed to store a graph and rebuild it.
struct GraphData {
    HnswParams params;
    std::vector<std::uint8_t> levels;
    std::vector<std::uint8_t> linked;
    std::vector<NodeId> ground;              ///< level 0: count followed by links, fixed stride
    std::vector<std::vector<NodeId>> upper;  ///< per node: levels 1.. in the same layout
    NodeId entry = std::numeric_limits<NodeId>::max();
};

/// Hierarchical navigable small world graph (Malkov and Yashunin, 2016) over slots of a VectorSet.
///
/// Threads: any number of concurrent searches, or one bulk `build` (parallel inside), or one other
/// writer. SearchEngine provides the lock that keeps those apart.
class HnswGraph {
  public:
    static constexpr NodeId kNone = std::numeric_limits<NodeId>::max();
    static constexpr std::uint8_t kMaxLevel = 15;

    explicit HnswGraph(HnswParams params);
    /// Checks every size, level and link. Throws std::invalid_argument if anything is out of range.
    explicit HnswGraph(GraphData data);

    [[nodiscard]] const GraphData& data() const noexcept { return data_; }
    [[nodiscard]] std::size_t size() const noexcept { return data_.levels.size(); }
    [[nodiscard]] bool linked(NodeId id) const noexcept { return data_.linked[id] != 0; }
    [[nodiscard]] std::span<const NodeId> links(NodeId id, unsigned level) const noexcept;
    [[nodiscard]] std::size_t memory_bytes() const noexcept;

    /// Links every slot of `vectors` that isn't in the graph yet.
    void build(const VectorSet& vectors, unsigned threads);
    /// Links one slot: either the next new one or one freed by `remove_nodes`.
    void insert(const VectorSet& vectors, NodeId id);

    /// Takes nodes out and joins up the neighbourhoods they leave behind. Returns the number of
    /// nodes whose links changed.
    std::size_t remove_nodes(const VectorSet& vectors, std::span<const NodeId> dead);
    /// Makes every node reachable from the entry point again. Returns how many were not.
    std::size_t relink_unreachable(const VectorSet& vectors);
    [[nodiscard]] std::vector<NodeId> unreachable() const;

    /// The best `breadth` accepted nodes found, nearest first. `score(id)` is the distance from the
    /// query and `accept(id)` the filter.
    template <typename Score, typename Accept>
    [[nodiscard]] std::vector<Neighbour> search(const Score& score, const Accept& accept,
                                                std::size_t breadth, Traversal traversal,
                                                SearchScratch& scratch, SearchCost& cost) const {
        if (data_.entry == kNone || breadth == 0) {
            return {};
        }
        const auto read = [this](NodeId id, unsigned level, unsigned) { return links(id, level); };
        Neighbour at{score(data_.entry), data_.entry};
        ++cost.distances;
        for (unsigned level = data_.levels[data_.entry]; level > 0; --level) {
            at = descend(score, read, at, level, cost);
        }
        explore(score, accept, read, at, 0, breadth, traversal, scratch, cost);
        std::sort(scratch.best.begin(), scratch.best.end());
        return scratch.best;
    }

  private:
    static constexpr std::size_t kStripes = 1024;

    [[nodiscard]] std::uint32_t capacity(unsigned level) const noexcept {
        return level == 0 ? 2 * data_.params.max_links : data_.params.max_links;
    }
    [[nodiscard]] NodeId* slot(NodeId id, unsigned level) noexcept;
    [[nodiscard]] std::uint8_t level_for(NodeId id) const noexcept;
    [[nodiscard]] std::mutex& stripe(NodeId id) const noexcept {
        return (*stripes_)[id % kStripes];
    }

    void grow(std::size_t nodes);
    void link(const VectorSet& vectors, NodeId id, SearchScratch& scratch);
    void connect(const VectorSet& vectors, NodeId from, NodeId to, unsigned level);
    void splice(NodeId near, NodeId id) noexcept;
    [[nodiscard]] NodeId nearest_to(const VectorSet& vectors, NodeId id,
                                    SearchScratch& scratch) const;
    void flood(NodeId from, std::vector<std::uint8_t>& seen) const;
    [[nodiscard]] std::vector<NodeId> choose(const VectorSet& vectors,
                                             std::span<const Neighbour> nearest_first,
                                             std::size_t limit) const;
    void write_links(NodeId id, unsigned level, std::span<const NodeId> links) noexcept;

    /// Walks to the nearest node on one level, one step at a time.
    template <typename Score, typename Read>
    [[nodiscard]] static Neighbour descend(const Score& score, const Read& read, Neighbour at,
                                           unsigned level, SearchCost& cost) {
        for (bool moved = true; moved;) {
            moved = false;
            for (const NodeId next : read(at.id, level, 0)) {
                const Neighbour candidate{score(next), next};
                ++cost.distances;
                if (candidate < at) {
                    at = candidate;
                    moved = true;
                }
            }
        }
        return at;
    }

    /// Best-first search on one level. Leaves the result in scratch.best (unordered).
    template <typename Score, typename Accept, typename Read>
    void explore(const Score& score, const Accept& accept, const Read& read, Neighbour start,
                 unsigned level, std::size_t breadth, Traversal traversal, SearchScratch& scratch,
                 SearchCost& cost) const {
        scratch.begin(size());
        auto& frontier = scratch.frontier;
        auto& best = scratch.best;
        const auto offer = [&](Neighbour node, bool accepted) {
            if (best.size() >= breadth && best.front() < node) {
                return;
            }
            frontier.push_back(node);
            std::push_heap(frontier.begin(), frontier.end(), std::greater<>{});
            if (!accepted) {
                return;
            }
            best.push_back(node);
            std::push_heap(best.begin(), best.end());
            if (best.size() > breadth) {
                std::pop_heap(best.begin(), best.end());
                best.pop_back();
            }
        };
        const auto evaluate = [&](NodeId id, bool accepted) {
            ++cost.distances;
            offer({score(id), id}, accepted);
        };

        scratch.visit(start.id);
        offer(start, accept(start.id));
        while (!frontier.empty()) {
            const Neighbour current = frontier.front();
            if (best.size() >= breadth && best.front() < current) {
                break;
            }
            std::pop_heap(frontier.begin(), frontier.end(), std::greater<>{});
            frontier.pop_back();
            ++cost.expanded;

            if (traversal == Traversal::Navigate) {
                for (const NodeId next : read(current.id, level, 0)) {
                    if (scratch.visit(next)) {
                        evaluate(next, accept(next));
                    }
                }
                continue;
            }
            // Two-hop: a rejected neighbour is a bridge, never a result, so its distance is never
            // computed. The cap keeps one expansion as wide as a normal node.
            std::uint32_t budget = capacity(level);
            for (const NodeId next : read(current.id, level, 0)) {
                if (budget == 0) {
                    break;
                }
                if (scratch.seen(next)) {
                    continue;
                }
                scratch.visit(next);
                if (accept(next)) {
                    evaluate(next, true);
                    --budget;
                    continue;
                }
                for (const NodeId beyond : read(next, level, 1)) {
                    if (budget == 0) {
                        break;
                    }
                    if (!scratch.seen(beyond) && accept(beyond)) {
                        scratch.visit(beyond);
                        evaluate(beyond, true);
                        --budget;
                    }
                }
            }
        }
    }

    GraphData data_;
    std::unique_ptr<std::array<std::mutex, kStripes>> stripes_;
    std::unique_ptr<std::mutex> entry_mutex_;
};

}  // namespace pvs
