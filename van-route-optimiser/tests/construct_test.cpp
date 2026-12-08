#include "vro/construct.hpp"

#include <gtest/gtest.h>

#include "test_util.hpp"

using namespace vro;
using fixtures::Point;

namespace {

int served(const Solution& sol) {
    int n = 0;
    for (const auto& r : sol.routes) n += static_cast<int>(r.size());
    return n;
}

}  // namespace

TEST(Construct, NearestNeighbourAndSavingsGiveValidCompletePlans) {
    const Instance inst = fixtures::generated(150);
    for (const Solution& sol : {nearest_neighbour(inst), clarke_wright(inst)}) {
        const auto problems = check_solution(inst, sol);
        EXPECT_TRUE(problems.empty()) << problems.front();
        EXPECT_EQ(served(sol) + static_cast<int>(sol.unassigned.size()), 150);
        EXPECT_TRUE(sol.unassigned.empty());
        EXPECT_GE(static_cast<int>(sol.routes.size()), inst.min_vans_by_capacity());
    }
}

TEST(Construct, SavingsDrivesFewerKilometresThanNearestNeighbour) {
    // Savings minimises distance; with tight windows it can still use more vans than nearest
    // neighbour (measured and discussed in the README), so only distance is asserted here.
    const Instance inst = fixtures::generated(150);
    EXPECT_LT(compute_kpis(inst, clarke_wright(inst)).km,
              compute_kpis(inst, nearest_neighbour(inst)).km);
}

TEST(Construct, SavingsMergesAlongALine) {
    // Four customers in a row east of the depot: one van should do them all in order.
    const Instance inst = fixtures::plane({{1000, 0}, {2000, 0}, {3000, 0}, {4000, 0}});
    const Solution sol = clarke_wright(inst);
    ASSERT_EQ(sol.routes.size(), 1U);
    const std::vector<int> forward{1, 2, 3, 4};
    const std::vector<int> backward{4, 3, 2, 1};
    EXPECT_TRUE(sol.routes[0] == forward || sol.routes[0] == backward);
}

class InsertionKind : public ::testing::TestWithParam<int> {};

TEST_P(InsertionKind, BuildsAValidPlanFromNothing) {
    const Instance inst = fixtures::generated(120, 11);
    Solution sol;
    for (int v = 1; v < inst.nodes(); ++v) sol.unassigned.push_back(v);
    Rng rng(5);
    switch (GetParam()) {
        case 0:
            greedy_insert(inst, sol);
            break;
        case 1:
            regret_insert(inst, sol, 2);
            break;
        case 2:
            regret_insert(inst, sol, 3);
            break;
        default:
            noisy_greedy_insert(inst, sol, rng, 0.2);
    }
    EXPECT_TRUE(check_solution(inst, sol).empty());
    EXPECT_TRUE(sol.unassigned.empty());
}

INSTANTIATE_TEST_SUITE_P(All, InsertionKind, ::testing::Values(0, 1, 2, 3));

TEST(Construct, UnreachableCustomerIsLeftUnassignedNotForced) {
    // 300 km away with a window that closes at 08:30: no van can get there in time.
    const Instance inst =
        fixtures::plane({{1000, 0}, {300000, 0, 1, hours(8), hours(8) + minutes(30)}});
    for (const Solution& sol : {nearest_neighbour(inst), clarke_wright(inst)}) {
        EXPECT_TRUE(check_solution(inst, sol).empty());
        ASSERT_EQ(sol.unassigned.size(), 1U);
        EXPECT_EQ(sol.unassigned[0], 2);
    }
}

TEST(Construct, FleetLimitIsNeverExceeded) {
    Fleet fleet;
    fleet.vans = 2;
    const Instance inst = fixtures::generated(120, 7, fleet);
    for (const Solution& sol : {nearest_neighbour(inst), clarke_wright(inst)}) {
        EXPECT_TRUE(check_solution(inst, sol).empty());
        EXPECT_LE(sol.routes.size(), 2U);
        EXPECT_GT(sol.unassigned.size(), 0U);  // 120 drops do not fit in two vans
    }
}

TEST(Construct, RegretPrefersCustomersWithFewOptions) {
    // Customer 3 is far out with a window closing at 08:08: it only works as the first stop of
    // the single van. Regret gives it a huge score (one option left), so it is placed first.
    Fleet fleet;
    fleet.vans = 1;
    const Instance inst = fixtures::plane({{1000, 0, 1, hours(8), hours(18), 600},
                                           {1100, 0, 1, hours(8), hours(18), 600},
                                           {5000, 0, 1, hours(8), hours(8) + 500, 0}},
                                          fleet);
    Solution sol;
    sol.unassigned = {1, 2, 3};
    regret_insert(inst, sol, 2);
    EXPECT_TRUE(check_solution(inst, sol).empty());
    EXPECT_TRUE(sol.unassigned.empty());
}
