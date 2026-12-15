#include "hyd/solver.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <limits>
#include <numbers>

#include "helpers.hpp"
#include "hyd/generator.hpp"
#include "hyd/simulation.hpp"

namespace hyd {
namespace {

using test::add_pipe;
using test::one_pipe;

constexpr SolverOptions kFixed{.demand_model = DemandModel::Fixed};

double hazen_williams(double flow, double length, double diameter, double c) {
    return 10.6668295 * length * std::pow(flow, 1.852) /
           (std::pow(c, 1.852) * std::pow(diameter, 4.871));
}

TEST(Solver, OnePipeMatchesTheHazenWilliamsFormula) {
    const auto net = one_pipe();
    HydraulicSolver solver(net, kFixed);
    const auto state = solver.solve(Conditions::from(net));
    ASSERT_TRUE(state.converged);
    EXPECT_NEAR(state.flow[0], 0.02, 1e-9);
    EXPECT_NEAR(state.head[1], 50.0 - hazen_williams(0.02, 1000.0, 0.2, 100.0), 1e-6);
}

TEST(Solver, MinorLossAddsVelocityHeads) {
    auto net = one_pipe();
    net.links[0].minor_loss = 10.0;
    HydraulicSolver solver(net, kFixed);
    const auto state = solver.solve(Conditions::from(net));
    const double velocity = 0.02 / (std::numbers::pi * 0.01);
    const double expected = 50.0 - hazen_williams(0.02, 1000.0, 0.2, 100.0) -
                            10.0 * velocity * velocity / (2.0 * 9.80665);
    EXPECT_NEAR(state.head[1], expected, 1e-6);
}

TEST(Solver, ParallelPipesShareFlowSoTheirLossesAreEqual) {
    auto net = one_pipe(0.05);
    std::ignore = net.add_link(
        {.id = "P2", .from = 0, .to = 1, .length = 1000.0, .diameter = 0.15, .roughness = 100.0});
    HydraulicSolver solver(net, kFixed);
    const auto state = solver.solve(Conditions::from(net));
    EXPECT_NEAR(state.flow[0] + state.flow[1], 0.05, 1e-9);
    // Same loss means flow scales with diameter^(4.871/1.852).
    EXPECT_NEAR(state.flow[0] / state.flow[1], std::pow(0.2 / 0.15, 4.871 / 1.852), 1e-5);
}

TEST(Solver, PumpRunsWhereItsCurveMeetsTheSystem) {
    Network net;
    const auto low = net.add_node({.id = "R", .type = NodeType::Reservoir, .elevation = 10.0});
    const auto suction = net.add_node({.id = "S"});
    const auto delivery = net.add_node({.id = "D"});
    const auto high = net.add_node({.id = "H", .type = NodeType::Reservoir, .elevation = 40.0});
    add_pipe(net, "P1", low, suction, 50.0, 0.3);
    const auto pump = net.add_link({.id = "PU",
                                    .type = LinkType::Pump,
                                    .from = suction,
                                    .to = delivery,
                                    .curve = PumpCurve::from_design_point(0.04, 45.0)});
    add_pipe(net, "P2", delivery, high, 800.0, 0.2);
    HydraulicSolver solver(net, kFixed);
    const auto state = solver.solve(Conditions::from(net));
    ASSERT_TRUE(state.converged);
    const double q = state.flow[pump];
    EXPECT_GT(q, 0.0);
    EXPECT_NEAR(state.head[delivery] - state.head[suction], net.links[pump].curve.gain(q), 1e-5);
    EXPECT_NEAR(state.head[delivery] - 40.0, hazen_williams(q, 800.0, 0.2, 130.0), 1e-5);
}

TEST(Solver, PumpTooWeakForTheLiftPassesNothingRatherThanRunningBackwards) {
    Network net;
    const auto low = net.add_node({.id = "R", .type = NodeType::Reservoir, .elevation = 0.0});
    const auto mid = net.add_node({.id = "J"});
    const auto high = net.add_node({.id = "H", .type = NodeType::Reservoir, .elevation = 100.0});
    const auto pump = net.add_link({.id = "PU",
                                    .type = LinkType::Pump,
                                    .from = low,
                                    .to = mid,
                                    .curve = PumpCurve::from_design_point(0.02, 30.0)});
    add_pipe(net, "P", mid, high);
    HydraulicSolver solver(net, kFixed);
    const auto state = solver.solve(Conditions::from(net));
    ASSERT_TRUE(state.converged);
    EXPECT_NEAR(state.flow[pump], 0.0, 2e-6);
    EXPECT_NEAR(state.head[mid], 100.0, 1e-4);
}

TEST(Solver, CheckValveBlocksReverseFlow) {
    Network net;
    const auto low = net.add_node({.id = "L", .type = NodeType::Reservoir, .elevation = 20.0});
    const auto high = net.add_node({.id = "H", .type = NodeType::Reservoir, .elevation = 60.0});
    const auto tap = net.add_node({.id = "J", .base_demand = 0.005});
    const auto valve = add_pipe(net, "CV", low, tap);
    net.links[valve].type = LinkType::CheckValvePipe;
    const auto feed = add_pipe(net, "P", high, tap);
    HydraulicSolver solver(net, kFixed);
    const auto state = solver.solve(Conditions::from(net));
    ASSERT_TRUE(state.converged);
    EXPECT_NEAR(state.flow[valve], 0.0, 1e-6);
    EXPECT_NEAR(state.flow[feed], 0.005, 1e-6);
}

struct PrvCase {
    const char* name;
    double source_head;
    double demand;
    double setting;
    PrvState expected;
};

class PrvStates : public testing::TestWithParam<PrvCase> {};

TEST_P(PrvStates, SettlesInTheRightState) {
    const auto& c = GetParam();
    Network net;
    const auto source =
        net.add_node({.id = "R", .type = NodeType::Reservoir, .elevation = c.source_head});
    const auto inlet = net.add_node({.id = "A"});
    const auto outlet = net.add_node({.id = "B"});
    const auto tap = net.add_node({.id = "C", .base_demand = c.demand});
    add_pipe(net, "P1", source, inlet);
    const auto prv = net.add_link({.id = "V",
                                   .type = LinkType::PressureReducingValve,
                                   .from = inlet,
                                   .to = outlet,
                                   .diameter = 0.15,
                                   .setting = c.setting});
    add_pipe(net, "P2", outlet, tap);
    if (c.expected == PrvState::Closed) {
        // A second source keeps the outlet above both the setting and the inlet.
        const auto strong =
            net.add_node({.id = "S", .type = NodeType::Reservoir, .elevation = 80.0});
        add_pipe(net, "P3", strong, tap);
    }
    HydraulicSolver solver(net, kFixed);
    const auto state = solver.solve(Conditions::from(net));
    ASSERT_TRUE(state.converged);
    EXPECT_EQ(state.prv[prv], c.expected);
    if (c.expected == PrvState::Active) {
        EXPECT_NEAR(state.head[outlet], c.setting, 1e-5);
        EXPECT_NEAR(state.flow[prv], c.demand, 1e-7);
        EXPECT_GT(state.head[inlet], state.head[outlet]);
    } else if (c.expected == PrvState::Open) {
        EXPECT_LT(state.head[outlet], c.setting);
        EXPECT_NEAR(state.head[outlet], state.head[inlet], 1e-3);
    } else {
        EXPECT_NEAR(state.flow[prv], 0.0, 1e-6);
    }
    EXPECT_LT(solver.worst_imbalance(state), 1e-7);
}

INSTANTIATE_TEST_SUITE_P(All, PrvStates,
                         testing::Values(PrvCase{"active", 60.0, 0.01, 30.0, PrvState::Active},
                                         PrvCase{"open", 25.0, 0.01, 30.0, PrvState::Open},
                                         PrvCase{"closed", 60.0, 0.01, 30.0, PrvState::Closed}),
                         [](const auto& instance) { return std::string{instance.param.name}; });

class WagnerDemand : public testing::TestWithParam<double> {};

TEST_P(WagnerDemand, DeliversTheSquareRootOfPressure) {
    // A tiny demand leaves pressure at the source head, so the share can be checked exactly.
    auto net = one_pipe(1e-5);
    net.nodes[0].elevation = GetParam();
    HydraulicSolver solver(net);
    const auto state = solver.solve(Conditions::from(net));
    ASSERT_TRUE(state.converged);
    const double share = std::clamp(GetParam() / 10.0, 0.0, 1.0);
    EXPECT_NEAR(state.delivered[1] / 1e-5, std::sqrt(share), 1e-3);
}

INSTANTIATE_TEST_SUITE_P(Pressures, WagnerDemand,
                         testing::Values(-5.0, 0.0, 0.1, 2.5, 5.0, 9.9, 10.0, 45.0));

TEST(Solver, FixedDemandPredictsImpossiblePressuresThatPressureDrivenDemandAvoids) {
    const auto net = one_pipe(0.12);
    HydraulicSolver fixed(net, kFixed);
    HydraulicSolver driven(net);
    const auto conditions = Conditions::from(net);
    const auto a = fixed.solve(conditions);
    const auto b = driven.solve(conditions);
    EXPECT_LT(a.pressure(net, 1), -10.0);
    EXPECT_NEAR(a.total_delivered(), 0.12, 1e-12);
    EXPECT_GT(b.pressure(net, 1), 0.0);
    EXPECT_LT(b.total_delivered(), 0.12);
}

TEST(Solver, LeakFollowsTheOrificeLaw) {
    const auto net = one_pipe(0.0);
    HydraulicSolver solver(net);
    auto conditions = Conditions::from(net);
    conditions.leak[1] = orifice_coefficient(0.02);
    const auto state = solver.solve(conditions);
    ASSERT_TRUE(state.converged);
    EXPECT_NEAR(state.leakage[1], conditions.leak[1] * std::sqrt(state.pressure(net, 1)), 1e-8);
    EXPECT_NEAR(state.flow[0], state.leakage[1], 1e-8);
}

TEST(Solver, JunctionsBehindAShutPipeAreCutOffNotSingular) {
    auto net = one_pipe();
    const auto end = net.add_node({.id = "K", .elevation = 5.0, .base_demand = 0.001});
    const auto branch = add_pipe(net, "P2", 1, end);
    HydraulicSolver solver(net);
    auto conditions = Conditions::from(net);
    conditions.gate[branch] = FlowGate::Shut;
    const auto state = solver.solve(conditions);
    ASSERT_TRUE(state.converged);
    EXPECT_TRUE(state.cut_off[end]);
    EXPECT_FALSE(state.cut_off[1]);
    EXPECT_EQ(state.delivered[end], 0.0);
    EXPECT_DOUBLE_EQ(state.pressure(net, end), 0.0);
}

TEST(Solver, WarmAndColdStartsAgree) {
    const auto net = make_town({.columns = 6, .rows = 5});
    HydraulicSolver solver(net);
    const auto before = solver.solve(Conditions::from(net, 1.5));
    auto conditions = Conditions::from(net, 1.5);
    conditions.leak[*net.find_node("B0012")] += orifice_coefficient(0.05);
    const auto cold = solver.solve(conditions);
    const auto warm = solver.solve(conditions, &before);
    ASSERT_TRUE(cold.converged && warm.converged);
    for (std::size_t n = 0; n < net.nodes.size(); ++n)
        EXPECT_NEAR(cold.head[n], warm.head[n], 1e-3);
}

class TownBalance : public testing::TestWithParam<std::tuple<std::uint64_t, double>> {};

TEST_P(TownBalance, EveryJunctionBalancesAndEveryPipeObeysItsHeadLoss) {
    const auto [seed, factor] = GetParam();
    const auto net = make_town({.columns = 7, .rows = 6, .seed = seed});
    HydraulicSolver solver(net);
    const auto state = solver.solve(Conditions::from(net, factor));
    ASSERT_TRUE(state.converged);
    EXPECT_LT(solver.worst_imbalance(state), 1e-7);
    for (std::size_t l = 0; l < net.links.size(); ++l) {
        const auto& link = net.links[l];
        if (!link.is_pipe() || link.status == LinkStatus::Closed) continue;
        const double q = std::abs(state.flow[l]);
        const double loss = hazen_williams(q, link.length, link.diameter, link.roughness);
        EXPECT_NEAR(std::abs(state.head[link.from] - state.head[link.to]), loss, 2e-4) << link.id;
    }
}

INSTANTIATE_TEST_SUITE_P(SeedsAndLoads, TownBalance,
                         testing::Combine(testing::Values(1U, 2U, 3U),
                                          testing::Values(0.0, 0.3, 1.0, 2.0, 6.0)));

TEST(Solver, RefusesUnusableNetworksAndMismatchedConditions) {
    Network lonely;
    std::ignore = lonely.add_node({.id = "J"});
    EXPECT_THROW(HydraulicSolver{lonely}, std::invalid_argument);

    const auto net = one_pipe();
    EXPECT_THROW(HydraulicSolver(net, {.min_pressure = 10.0}), std::invalid_argument);
    HydraulicSolver solver(net);
    EXPECT_THROW(std::ignore = solver.solve(Conditions{}), std::invalid_argument);
}

}  // namespace
}  // namespace hyd
