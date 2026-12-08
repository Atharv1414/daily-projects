#include <gtest/gtest.h>

#include <algorithm>
#include <stop_token>

#include "test_util.hpp"
#include "vro/construct.hpp"
#include "vro/local_search.hpp"
#include "vro/solver.hpp"

using namespace vro;
using fixtures::Point;

namespace {

std::vector<int> sorted_customers(const Solution& sol) {
    std::vector<int> all = sol.unassigned;
    for (const auto& r : sol.routes) all.insert(all.end(), r.begin(), r.end());
    std::sort(all.begin(), all.end());
    return all;
}

AlnsConfig small_config(int iterations, std::uint64_t seed = 1) {
    AlnsConfig cfg;
    cfg.iterations = iterations;
    cfg.seed = seed;
    cfg.segment = 50;
    return cfg;
}

}  // namespace

TEST(LocalSearch, NeverWorsensAndKeepsThePlanValid) {
    const Instance inst = fixtures::generated(150);
    Solution sol = nearest_neighbour(inst);
    const Pence before = objective(inst, sol);
    Rng rng(1);
    const LocalSearchStats stats = improve(inst, sol, rng);
    EXPECT_TRUE(check_solution(inst, sol).empty());
    EXPECT_EQ(objective(inst, sol), before - stats.gained);
    EXPECT_GT(stats.total_moves(), 10);
    EXPECT_LT(objective(inst, sol), before);
}

TEST(LocalSearch, UntanglesACrossedRoute) {
    // Square corners visited in a crossing order 1,3,2,4; 2-opt removes the crossing.
    const Instance inst =
        fixtures::plane({{1000, 1000}, {1000, -1000}, {3000, 1000}, {3000, -1000}});
    Solution sol{{{1, 4, 3, 2}}, {}};
    const Pence crossed = objective(inst, sol);
    Rng rng(2);
    (void)improve(inst, sol, rng);
    EXPECT_LT(objective(inst, sol), crossed);
    EXPECT_TRUE(check_solution(inst, sol).empty());
}

TEST(LocalSearch, MergesTwoVansWhenOneCanDoBoth) {
    const Instance inst = fixtures::plane({{1000, 0}, {1200, 0}});
    Solution sol{{{1}, {2}}, {}};
    Rng rng(3);
    const auto stats = improve(inst, sol, rng);
    EXPECT_EQ(sol.routes.size(), 1U);  // the van day rate is saved
    EXPECT_GE(stats.gained, inst.fleet().van_day - 1000);
}

class DestroyKind : public ::testing::TestWithParam<int> {};

TEST_P(DestroyKind, RemovesCustomersWithoutLosingAny) {
    const Instance inst = fixtures::generated(100);
    Solution sol = clarke_wright(inst);
    const auto before = sorted_customers(sol);
    Rng rng(4);
    const auto kind = static_cast<Destroy>(GetParam());
    destroy(inst, sol, kind, 12, rng);
    EXPECT_EQ(sorted_customers(sol), before);
    if (kind == Destroy::Route) {
        EXPECT_GT(sol.unassigned.size(), 0U);
    } else {
        EXPECT_EQ(sol.unassigned.size(), 12U);
    }
    EXPECT_TRUE(std::none_of(sol.routes.begin(), sol.routes.end(),
                             [](const auto& r) { return r.empty(); }));
}

INSTANTIATE_TEST_SUITE_P(All, DestroyKind, ::testing::Values(0, 1, 2, 3));

TEST(Alns, ImprovesOnSavingsAndStaysValid) {
    const Instance inst = fixtures::generated(120);
    const Solution start = clarke_wright(inst);
    const auto result = run_alns(inst, start, small_config(600));
    EXPECT_TRUE(check_solution(inst, result.best).empty());
    EXPECT_LT(result.cost, objective(inst, start));
    EXPECT_EQ(result.cost, objective(inst, result.best));
    EXPECT_GT(result.stats.new_best, 0);
    // The trace of best costs only goes down.
    for (std::size_t i = 1; i < result.stats.best_trace.size(); ++i) {
        EXPECT_LT(result.stats.best_trace[i].second, result.stats.best_trace[i - 1].second);
    }
}

TEST(Alns, IsDeterministicForASeed) {
    const Instance inst = fixtures::generated(80);
    const Solution start = clarke_wright(inst);
    const auto a = run_alns(inst, start, small_config(300, 9));
    const auto b = run_alns(inst, start, small_config(300, 9));
    EXPECT_EQ(a.cost, b.cost);
    EXPECT_EQ(a.best.routes, b.best.routes);
}

// The exact solver is the oracle: on small random instances ALNS must reach the optimum.
class ExactOracle : public ::testing::TestWithParam<std::uint64_t> {};

TEST_P(ExactOracle, AlnsFindsTheOptimumOnTinyInstances) {
    Fleet fleet;
    fleet.vans = 3;
    fleet.capacity = 60;
    const Instance inst = fixtures::random_plane(GetParam(), 7, fleet);
    const auto exact = solve_exact(inst);
    ASSERT_TRUE(exact.has_value());
    EXPECT_TRUE(check_solution(inst, *exact).empty());
    const Pence optimum = objective(inst, *exact);

    for (const Solution& heuristic : {nearest_neighbour(inst), clarke_wright(inst)}) {
        EXPECT_GE(objective(inst, heuristic), optimum);
    }
    const auto result = run_alns(inst, clarke_wright(inst), small_config(800, GetParam()));
    EXPECT_EQ(result.cost, optimum);
}

INSTANTIATE_TEST_SUITE_P(Seeds, ExactOracle, ::testing::Values(11, 12, 13, 14, 15, 16, 17, 18));

TEST(Exact, RefusesLargeInstances) {
    EXPECT_FALSE(solve_exact(fixtures::generated(9)).has_value());
}

TEST(Parallel, BestOfWorkersIsDeterministicAndMatchesASingleRun) {
    const Instance inst = fixtures::generated(80);
    const Solution start = clarke_wright(inst);
    const AlnsConfig cfg = small_config(200, 21);
    const auto a = solve_parallel(inst, start, cfg, 3);
    const auto b = solve_parallel(inst, start, cfg, 3);
    EXPECT_EQ(a.best.cost, b.best.cost);
    EXPECT_EQ(a.best_worker, b.best_worker);
    ASSERT_EQ(a.worker_costs.size(), 3U);
    EXPECT_EQ(a.best.cost, *std::min_element(a.worker_costs.begin(), a.worker_costs.end()));
    EXPECT_EQ(a.total_iterations, 600);

    AlnsConfig same = cfg;
    same.seed = cfg.seed + static_cast<std::uint64_t>(a.best_worker);
    EXPECT_EQ(run_alns(inst, start, same).cost, a.best.cost);
}

TEST(Parallel, StopRequestEndsTheSearchAtOnce) {
    const Instance inst = fixtures::generated(60);
    std::stop_source source;
    source.request_stop();
    const auto r =
        solve_parallel(inst, clarke_wright(inst), small_config(100000), 2, source.get_token());
    EXPECT_EQ(r.total_iterations, 0);
    EXPECT_TRUE(check_solution(inst, r.best.best).empty());
}

TEST(Alns, TimeLimitIsRespected) {
    const Instance inst = fixtures::generated(100);
    AlnsConfig cfg = small_config(10'000'000);
    cfg.time_limit = std::chrono::milliseconds(150);
    const auto r = run_alns(inst, clarke_wright(inst), cfg);
    EXPECT_LT(r.stats.iterations, 10'000'000);
    EXPECT_LT(r.stats.seconds, 2.0);
    EXPECT_TRUE(check_solution(inst, r.best).empty());
}
