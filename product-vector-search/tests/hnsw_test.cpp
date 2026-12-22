#include "pvs/hnsw.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <stdexcept>

#include "fixtures.hpp"
#include "pvs/ivf.hpp"

namespace pvs {
namespace {

constexpr auto kEveryone = [](NodeId) { return true; };

std::vector<Neighbour> brute_force(const VectorSet& set, const float* query, std::size_t k) {
    TopK top(k);
    for (NodeId i = 0; i < set.size(); ++i) {
        top.offer({squared_l2(query, set.row(i), set.dim()), i});
    }
    return top.take_sorted();
}

std::vector<Neighbour> find(const HnswGraph& graph, const VectorSet& set, const float* query,
                            std::size_t breadth) {
    SearchScratch scratch;
    SearchCost cost;
    return graph.search([&](NodeId id) { return squared_l2(query, set.row(id), set.dim()); },
                        kEveryone, breadth, Traversal::Navigate, scratch, cost);
}

double recall(const HnswGraph& graph, const VectorSet& set, std::size_t breadth) {
    const auto queries = test::random_set(100, set.dim(), 77);
    std::size_t found = 0;
    for (NodeId q = 0; q < queries.size(); ++q) {
        const auto truth = brute_force(set, queries.row(q), 10);
        const auto hits = find(graph, set, queries.row(q), breadth);
        for (const auto& wanted : truth) {
            found += static_cast<std::size_t>(
                std::count_if(hits.begin(), hits.end(),
                              [&](const Neighbour& hit) { return hit.id == wanted.id; }));
        }
    }
    return static_cast<double>(found) / 1000.0;
}

void expect_well_formed(const HnswGraph& graph) {
    // The validating constructor checks sizes, link counts, levels and targets.
    EXPECT_NO_THROW(HnswGraph{GraphData(graph.data())});
    EXPECT_TRUE(graph.unreachable().empty());
    for (NodeId id = 0; id < graph.size(); ++id) {
        for (unsigned level = 0; level <= graph.data().levels[id]; ++level) {
            const auto view = graph.links(id, level);
            std::vector<NodeId> links(view.begin(), view.end());
            std::sort(links.begin(), links.end());
            EXPECT_EQ(std::adjacent_find(links.begin(), links.end()), links.end());
            EXPECT_FALSE(std::binary_search(links.begin(), links.end(), id));
        }
    }
}

TEST(Hnsw, EmptyAndSingleNodeGraphs) {
    HnswGraph graph(HnswParams{8, 40, 1});
    const auto set = test::random_set(1, 8, 1);
    EXPECT_TRUE(find(graph, set, set.row(0), 5).empty());
    graph.build(set, 1);
    const auto hits = find(graph, set, set.row(0), 5);
    ASSERT_EQ(hits.size(), 1U);
    EXPECT_EQ(hits[0].id, 0U);
}

class HnswThreads : public ::testing::TestWithParam<unsigned> {};

TEST_P(HnswThreads, FindsNearlyAllTrueNeighbours) {
    const auto set = test::random_set(1500, 16, 5);
    HnswGraph graph(HnswParams{8, 60, 1});
    graph.build(set, GetParam());
    expect_well_formed(graph);
    EXPECT_GT(recall(graph, set, 80), 0.95);
}
INSTANTIATE_TEST_SUITE_P(Threads, HnswThreads, ::testing::Values(1U, 4U));

TEST(Hnsw, WiderSearchNeverFindsAWorseBestMatch) {
    const auto set = test::random_set(1000, 16, 6);
    HnswGraph graph(HnswParams{8, 60, 1});
    graph.build(set, 1);
    EXPECT_GE(recall(graph, set, 200), recall(graph, set, 10));
    const auto hits = find(graph, set, set.row(3), 50);
    EXPECT_TRUE(std::is_sorted(hits.begin(), hits.end()));
    EXPECT_EQ(hits.front().id, 3U);
}

TEST(Hnsw, SingleThreadedBuildIsReproducible) {
    const auto set = test::random_set(600, 12, 8);
    HnswGraph a(HnswParams{8, 40, 1});
    HnswGraph b(HnswParams{8, 40, 1});
    a.build(set, 1);
    b.build(set, 1);
    EXPECT_EQ(a.data().ground, b.data().ground);
    EXPECT_EQ(a.data().upper, b.data().upper);
}

TEST(Hnsw, IdenticalVectorsStayReachable) {
    // Every distance is zero, so the "nearer than an existing link" rule never prunes by distance.
    VectorSet set(8);
    std::vector<float> same(8, 0.0F);
    same[0] = 1.0F;
    for (int i = 0; i < 300; ++i) {
        set.push_back(same);
    }
    HnswGraph graph(HnswParams{4, 20, 1});
    graph.build(set, 1);
    EXPECT_TRUE(graph.unreachable().empty());
    // The walk may leave the entry point on an upper level and have no reason to come back to it.
    EXPECT_GE(find(graph, set, set.row(0), 300).size(), 299U);
}

TEST(Hnsw, TwoHopReturnsOnlyAcceptedNodesAndScoresNoOthers) {
    const auto set = test::random_set(1200, 12, 9);
    HnswGraph graph(HnswParams{8, 60, 1});
    graph.build(set, 1);
    const auto accept = [](NodeId id) { return id % 5 == 0; };
    SearchScratch scratch;
    SearchCost cost;
    std::size_t rejected_scores = 0;
    const auto hits = graph.search(
        [&](NodeId id) {
            rejected_scores += accept(id) ? 0U : 1U;
            return squared_l2(set.row(1), set.row(id), set.dim());
        },
        accept, 40, Traversal::TwoHop, scratch, cost);
    EXPECT_EQ(hits.size(), 40U);
    EXPECT_TRUE(
        std::all_of(hits.begin(), hits.end(), [&](const Neighbour& n) { return accept(n.id); }));
    // Only the unfiltered walk down the upper levels may score rejected nodes.
    EXPECT_LT(rejected_scores, 80U);
}

TEST(Hnsw, RemovingNodesRepairsTheGraph) {
    auto set = test::random_set(1500, 16, 10);
    HnswGraph graph(HnswParams{8, 60, 1});
    graph.build(set, 1);
    std::vector<NodeId> dead;
    for (NodeId id = 0; id < 1500; id += 3) {
        dead.push_back(id);
    }
    if (std::find(dead.begin(), dead.end(), graph.data().entry) == dead.end()) {
        dead.push_back(graph.data().entry);  // losing the entry point is the awkward case
    }
    EXPECT_GT(graph.remove_nodes(set, dead), 0U);
    expect_well_formed(graph);

    std::vector<std::uint8_t> gone(1500, 0);
    for (const NodeId id : dead) {
        gone[id] = 1;
    }
    VectorSet far(16);  // the same vectors with dead ones moved out of the way for brute force
    const std::vector<float> away(16, 100.0F);
    for (NodeId id = 0; id < 1500; ++id) {
        far.push_back(gone[id] != 0 ? std::span<const float>(away) : set.view(id));
    }
    EXPECT_GT(recall(graph, far, 80), 0.95);
}

TEST(Hnsw, FreedSlotsCanBeUsedAgain) {
    auto set = test::random_set(400, 12, 11);
    HnswGraph graph(HnswParams{8, 60, 1});
    graph.build(set, 1);
    const std::vector<NodeId> dead{5, 6, 7};
    graph.remove_nodes(set, dead);
    EXPECT_FALSE(graph.linked(6));
    const auto fresh = test::random_set(1, 12, 99);
    set.assign(6, fresh.view(0));
    graph.insert(set, 6);
    EXPECT_EQ(find(graph, set, fresh.row(0), 10).front().id, 6U);
    EXPECT_THROW(graph.insert(set, 6), std::invalid_argument);
    EXPECT_THROW(graph.remove_nodes(set, dead), std::invalid_argument);
    expect_well_formed(graph);
}

TEST(Hnsw, RemovingEverythingLeavesAUsableGraph) {
    const auto set = test::random_set(50, 8, 12);
    HnswGraph graph(HnswParams{4, 20, 1});
    graph.build(set, 1);
    std::vector<NodeId> all(50);
    for (NodeId id = 0; id < 50; ++id) {
        all[id] = id;
    }
    graph.remove_nodes(set, all);
    EXPECT_TRUE(find(graph, set, set.row(0), 5).empty());
    graph.insert(set, 20);
    EXPECT_EQ(find(graph, set, set.row(20), 5).size(), 1U);
}

TEST(Hnsw, RejectsBadParametersAndDamagedData) {
    EXPECT_THROW(HnswGraph(HnswParams{1, 50, 1}), std::invalid_argument);
    EXPECT_THROW(HnswGraph(HnswParams{16, 8, 1}), std::invalid_argument);

    const auto set = test::random_set(60, 8, 13);
    HnswGraph graph(HnswParams{4, 20, 1});
    graph.build(set, 1);
    auto link_past_the_end = graph.data();
    link_past_the_end.ground[1] = 60;
    EXPECT_THROW(HnswGraph(std::move(link_past_the_end)), std::invalid_argument);
    auto too_many_links = graph.data();
    too_many_links.ground[0] = 9;
    EXPECT_THROW(HnswGraph(std::move(too_many_links)), std::invalid_argument);
    auto no_entry = graph.data();
    no_entry.entry = HnswGraph::kNone;
    EXPECT_THROW(HnswGraph(std::move(no_entry)), std::invalid_argument);
    auto short_table = graph.data();
    short_table.linked.pop_back();
    EXPECT_THROW(HnswGraph(std::move(short_table)), std::invalid_argument);
}

}  // namespace
}  // namespace pvs
