#include "hyd/isolation.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <set>

#include "helpers.hpp"
#include "hyd/generator.hpp"
#include "hyd/parallel.hpp"

namespace hyd {
namespace {

/// R --P0--> A --P1--> B --P2--> C, 10 properties at each junction.
Network street() {
    Network net;
    const auto source = net.add_node({.id = "R", .type = NodeType::Reservoir, .elevation = 50.0});
    std::size_t previous = source;
    for (const char* id : {"A", "B", "C"}) {
        const auto node = net.add_node({.id = id, .base_demand = 0.0005, .customers = 10});
        test::add_pipe(net, std::string{"P"} + id, previous, node);
        previous = node;
    }
    return net;
}

TEST(Segments, WithoutValvesTheWholeStreetIsOneSection) {
    const auto plan = find_segments(street());
    ASSERT_EQ(plan.segments.size(), 1U);
    EXPECT_EQ(plan.segments[0].customers, 30);
    EXPECT_DOUBLE_EQ(plan.segments[0].pipe_length, 300.0);
}

TEST(Segments, AValveSplitsTheStreetAndIsListedOnBothSides) {
    auto net = street();
    net.valves.push_back({1, 1});  // on PB at A
    const auto plan = find_segments(net);
    ASSERT_EQ(plan.segments.size(), 2U);
    const auto& upstream = plan.segments[plan.segment_of_node[1]];
    const auto& downstream = plan.segments[plan.segment_of_node[2]];
    EXPECT_EQ(upstream.customers, 10);
    EXPECT_EQ(downstream.customers, 20);
    EXPECT_EQ(upstream.valves, std::vector<std::size_t>{0});
    EXPECT_EQ(downstream.valves, std::vector<std::size_t>{0});
    EXPECT_EQ(plan.segment_of_link[1], plan.segment_of_node[2]);
}

TEST(Segments, AValveThatALoopBypassesIsNotPartOfAnyShutOff) {
    auto net = street();
    test::add_pipe(net, "LOOP", 1, 2);
    net.valves.push_back({1, 1});
    const auto plan = find_segments(net);
    ASSERT_EQ(plan.segments.size(), 1U);
    EXPECT_TRUE(plan.segments[0].valves.empty());
    EXPECT_TRUE(rank_seized_valves(net, plan).empty());
}

TEST(Segments, PartitionEveryPipeAndJunctionOfTheTown) {
    const auto net = make_town({.columns = 8, .rows = 7});
    const auto plan = find_segments(net);
    std::set<std::size_t> links, nodes;
    int customers = 0;
    for (const auto& s : plan.segments) {
        for (const auto l : s.links) EXPECT_TRUE(links.insert(l).second);
        for (const auto n : s.nodes) EXPECT_TRUE(nodes.insert(n).second);
        customers += s.customers;
    }
    EXPECT_EQ(customers, net.total_customers());
    for (std::size_t l = 0; l < net.links.size(); ++l) {
        EXPECT_EQ(links.contains(l), net.links[l].is_pipe());
    }
}

TEST(Outages, SeparateInsideCutOffAndUntouchedProperties) {
    auto net = street();
    net.valves = {{1, 1}, {2, 2}};  // sections {A}, {PB, B}, {PC, C}
    const auto plan = find_segments(net);
    const HydraulicSolver solver(net);
    const auto ranked = rank_outages(solver, plan, 1.0, 1);
    ASSERT_EQ(ranked.size(), 3U);
    EXPECT_EQ(ranked[0].in_segment, 10);  // A: everyone beyond it loses supply too
    EXPECT_EQ(ranked[0].cut_off, 20);
    EXPECT_EQ(ranked[1].cut_off, 10);
    EXPECT_EQ(ranked[2].affected(), 10);
    EXPECT_NEAR(ranked[0].unserved, 0.0015, 1e-9);
}

TEST(Outages, ALoopKeepsPropertiesSuppliedButCanStarveThemOfPressure) {
    auto net = street();
    for (auto& node : net.nodes) node.base_demand *= 8.0;
    // A long thin alternative route to C.
    test::add_pipe(net, "THIN", 0, 3, 1500.0, 0.06);
    net.valves = {{1, 1}, {2, 2}, {3, 3}};
    const auto plan = find_segments(net);
    const HydraulicSolver solver(net);
    const auto ranked = rank_outages(solver, plan, 1.0, 1);
    const auto middle = std::ranges::find(ranked, plan.segment_of_node[2], &OutageImpact::segment);
    ASSERT_NE(middle, ranked.end());
    EXPECT_EQ(middle->cut_off, 0);
    EXPECT_EQ(middle->in_segment, 10);
    EXPECT_EQ(middle->low_pressure, 10);
    EXPECT_GT(middle->unserved, 0.00399);
}

TEST(Outages, RankingDoesNotDependOnThreadCount) {
    const auto net = make_town({.columns = 6, .rows = 5});
    const auto plan = find_segments(net);
    const HydraulicSolver solver(net);
    const auto one = rank_outages(solver, plan, 1.9, 1);
    const auto four = rank_outages(solver, plan, 1.9, 4);
    ASSERT_EQ(one.size(), four.size());
    for (std::size_t i = 0; i < one.size(); ++i) {
        EXPECT_EQ(one[i].segment, four[i].segment);
        EXPECT_EQ(one[i].affected(), four[i].affected());
        EXPECT_EQ(one[i].unserved, four[i].unserved);
        EXPECT_TRUE(one[i].converged);
    }
}

TEST(SeizedValves, RankByWhoElseLosesWater) {
    auto net = street();
    net.nodes[3].customers = 200;
    net.valves = {{1, 1}, {2, 2}};
    const auto ranked = rank_seized_valves(net, find_segments(net));
    ASSERT_EQ(ranked.size(), 2U);
    EXPECT_EQ(ranked[0].valve, 1U);
    EXPECT_EQ(ranked[0].extra_customers, 200);
    EXPECT_EQ(ranked[0].planned_customers, 10);
}

TEST(ParallelFor, RunsEveryItemOnceAndPassesOnTheFirstException) {
    std::vector<int> hits(1000, 0);
    parallel_for(hits.size(), 8, [] { return 0; }, [&](int&, std::size_t i) { ++hits[i]; });
    EXPECT_TRUE(std::ranges::all_of(hits, [](int h) { return h == 1; }));
    const auto fail = [] {
        parallel_for(
            100, 4, [] { return 0; },
            [](int&, std::size_t i) {
                if (i == 37) throw std::runtime_error("item 37");
            });
    };
    EXPECT_THROW(fail(), std::runtime_error);
    EXPECT_NO_THROW(parallel_for(0, 4, [] { return 0; }, [](int&, std::size_t) {}));
}

}  // namespace
}  // namespace hyd
