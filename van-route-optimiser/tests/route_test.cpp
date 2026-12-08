#include "vro/route.hpp"

#include <gtest/gtest.h>

#include <algorithm>

#include "test_util.hpp"
#include "vro/solution.hpp"

using namespace vro;
using fixtures::Point;

TEST(Route, EvaluatesDistanceTimeAndLoadByHand) {
    // Depot at 0, customers 1 km and 2 km east; 10 m/s gives 100 s per km.
    const Instance inst = fixtures::plane({{1000, 0, 3}, {2000, 0, 4}});
    const int route[] = {1, 2};
    const RouteStats s = evaluate_route(inst, route);
    EXPECT_TRUE(s.feasible);
    EXPECT_EQ(s.metres, 4000);
    EXPECT_EQ(s.load, 7);
    EXPECT_EQ(s.driving, 400);
    EXPECT_EQ(s.back, hours(8) + 400);
    EXPECT_EQ(s.waiting, 0);
    EXPECT_EQ(s.arc_cost, route_arc_cost(inst, route));
}

TEST(Route, WaitsForAWindowAndLeavesLateForTheFirstStop) {
    Point first{1000, 0, 1, hours(10), hours(11)};
    Point second{2000, 0, 1, hours(12), hours(13)};
    const Instance inst = fixtures::plane({first, second});
    const int route[] = {1, 2};
    const RouteStats s = evaluate_route(inst, route);
    EXPECT_TRUE(s.feasible);
    EXPECT_EQ(s.depart, hours(10) - 100);  // no idling outside the first door
    EXPECT_EQ(s.waiting, hours(12) - (hours(10) + 100));
    EXPECT_EQ(s.back, hours(12) + 200);
}

TEST(Route, FlagsLateArrivalOverloadAndOvertime) {
    Fleet fleet;
    fleet.capacity = 10;
    const Instance inst = fixtures::plane(
        {{1000, 0, 6, hours(8), hours(8)}, {2000, 0, 6, hours(8), hours(18), hours(10)}}, fleet);
    const int late[] = {1};
    EXPECT_FALSE(evaluate_route(inst, late).feasible);
    EXPECT_EQ(evaluate_route(inst, late).lateness, 100);

    const int both[] = {2, 1};
    const RouteStats s = evaluate_route(inst, both);
    EXPECT_FALSE(s.feasible);
    EXPECT_TRUE(s.over_capacity);
    EXPECT_TRUE(s.after_shift);
}

TEST(Route, EmptyRouteCostsNothing) {
    const Instance inst = fixtures::plane({{1000, 0}});
    const RouteStats s = evaluate_route(inst, {});
    EXPECT_TRUE(s.feasible);
    EXPECT_EQ(s.arc_cost, 0);
    EXPECT_EQ(s.back, hours(8));
}

// Property: the O(1) insertion test agrees with a full re-simulation, for every customer and
// every position, on many random feasible routes with tight windows.
class ScheduleProperty : public ::testing::TestWithParam<std::uint64_t> {};

TEST_P(ScheduleProperty, InsertionCheckMatchesFullSimulation) {
    Fleet fleet;
    fleet.capacity = 120;
    const Instance inst = fixtures::random_plane(GetParam(), 14, fleet);
    Rng rng(GetParam() * 31 + 1);
    int checked = 0;
    for (int trial = 0; trial < 60; ++trial) {
        std::vector<int> pool;
        for (int v = 1; v < inst.nodes(); ++v) pool.push_back(v);
        rng.shuffle(pool);
        std::vector<int> route;
        for (const int v : pool) {
            route.push_back(v);
            if (!evaluate_route(inst, route).feasible) route.pop_back();
            if (route.size() >= idx(rng.uniform_int(1, 6))) break;
        }
        const Schedule sched(inst, route);
        ASSERT_TRUE(sched.feasible());
        for (const int u : pool) {
            if (std::find(route.begin(), route.end(), u) != route.end()) continue;
            for (std::size_t pos = 0; pos <= route.size(); ++pos) {
                std::vector<int> with = route;
                with.insert(with.begin() + static_cast<std::ptrdiff_t>(pos), u);
                ASSERT_EQ(sched.can_insert(inst, u, pos), evaluate_route(inst, with).feasible)
                    << "u=" << u << " pos=" << pos;
                ASSERT_EQ(sched.insertion_delta(inst, u, pos),
                          route_arc_cost(inst, with) - route_arc_cost(inst, route));
                ++checked;
            }
        }
    }
    EXPECT_GT(checked, 300);
}

INSTANTIATE_TEST_SUITE_P(Seeds, ScheduleProperty, ::testing::Values(1, 2, 3, 4, 5, 6));

TEST(Check, AcceptsAValidPlanAndComputesKpis) {
    const Instance inst = fixtures::plane({{1000, 0, 3}, {2000, 0, 4}, {0, 1500, 5}});
    Solution sol{{{1, 2}, {3}}, {}};
    EXPECT_TRUE(check_solution(inst, sol).empty());
    const Kpis k = compute_kpis(inst, sol);
    EXPECT_EQ(k.vans, 2);
    EXPECT_EQ(k.served, 3);
    EXPECT_EQ(k.parcels, 12);
    EXPECT_DOUBLE_EQ(k.km, 7.0);
    EXPECT_EQ(objective(inst, sol), 2 * inst.fleet().van_day + route_arc_cost(inst, sol.routes[0]) +
                                        route_arc_cost(inst, sol.routes[1]));
}

TEST(Check, FindsEveryKindOfBrokenPlan) {
    Fleet fleet;
    fleet.vans = 1;
    const Instance inst =
        fixtures::plane({{1000, 0}, {2000, 0, 1, hours(8), hours(8)}, {0, 1500}}, fleet);
    Solution sol{{{1, 1, 2}, {7}}, {}};
    const auto problems = check_solution(inst, sol);
    auto has = [&](const std::string& text) {
        return std::any_of(problems.begin(), problems.end(),
                           [&](const std::string& p) { return p.find(text) != std::string::npos; });
    };
    EXPECT_TRUE(has("more than once"));
    EXPECT_TRUE(has("unknown node 7"));
    EXPECT_TRUE(has("C3 is missing"));
    EXPECT_TRUE(has("window closed at 08:00"));
    EXPECT_TRUE(has("2 vans used but only 1"));
}

TEST(Check, UnassignedCustomersArePenalised) {
    const Instance inst = fixtures::plane({{1000, 0}});
    Solution served{{{1}}, {}};
    Solution missed{{}, {1}};
    EXPECT_TRUE(check_solution(inst, missed).empty());
    EXPECT_EQ(objective(inst, missed), kUnassignedPenalty);
    EXPECT_LT(objective(inst, served), objective(inst, missed));
}
