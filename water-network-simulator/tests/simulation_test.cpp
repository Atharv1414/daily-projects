#include "hyd/simulation.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>

#include "helpers.hpp"
#include "hyd/generator.hpp"

namespace hyd {
namespace {

/// A tank alone supplying one junction, or being filled from a high reservoir.
Network tank_and_tap(double demand, double start_level) {
    Network net;
    const auto tank = net.add_node({.id = "T",
                                    .type = NodeType::Tank,
                                    .elevation = 30.0,
                                    .init_level = start_level,
                                    .min_level = 1.0,
                                    .max_level = 4.0,
                                    .diameter = 8.0});
    const auto tap = net.add_node({.id = "J", .base_demand = demand, .customers = 5});
    test::add_pipe(net, "P", tank, tap);
    return net;
}

TEST(Simulation, TankFallsAtTheRateDemandDrainsIt) {
    auto net = tank_and_tap(0.001, 3.0);
    net.times.duration = 3600.0 * 5;
    HydraulicSolver solver(net);
    const auto day = simulate_day(solver);
    ASSERT_EQ(day.steps.size(), 5U);
    const double fall_per_hour = 0.001 * 3600.0 / net.nodes[0].tank_area();
    EXPECT_NEAR(day.steps[4].tank_level[0], 3.0 - 4.0 * fall_per_hour, 1e-6);
    EXPECT_NEAR(day.totals.delivered, 0.001 * 3600.0 * 5, 1e-3);
}

TEST(Simulation, EmptyTankStopsSupplyingAtItsMinimumLevel) {
    const auto net = tank_and_tap(0.01, 2.0);
    HydraulicSolver solver(net);
    const auto day = simulate_day(solver);
    const double usable = net.nodes[0].tank_area() * 1.0;
    EXPECT_NEAR(day.totals.delivered, usable, 0.1);
    for (const auto& step : day.steps) EXPECT_GE(step.tank_level[0], 1.0 - 1e-3);
    EXPECT_GT(day.totals.low_pressure_property_hours, 5 * 20.0);
}

TEST(Simulation, FullTankRefusesMoreWater) {
    auto net = tank_and_tap(0.0, 3.5);
    const auto source = net.add_node({.id = "R", .type = NodeType::Reservoir, .elevation = 60.0});
    test::add_pipe(net, "F", source, 0);
    HydraulicSolver solver(net);
    const auto day = simulate_day(solver);
    EXPECT_NEAR(day.steps.back().tank_level[0], 4.0, 1e-3);
    EXPECT_NEAR(day.steps.back().state.flow[1], 0.0, 1e-6);
}

TEST(Simulation, LevelControlsSwitchThePumpAndLandOnTheLevel) {
    const auto net = make_town({.columns = 8, .rows = 7});
    HydraulicSolver solver(net);
    const auto day = simulate_day(solver);
    const auto tank = *net.find_node("HIGHMOOR");
    const auto pump = *net.find_link("PUMP1");
    const bool stopped =
        std::ranges::any_of(day.steps, [&](const TimeStep& s) { return !s.link_running[pump]; });
    EXPECT_TRUE(stopped);
    for (const auto& step : day.steps) {
        EXPECT_LT(step.tank_level[tank], 4.0 + 0.01) << "pump must stop at 4.0 m";
    }
}

TEST(Simulation, VolumesBalanceOverTheDayWithAndWithoutABurst) {
    const auto net = make_town({.columns = 8, .rows = 7});
    HydraulicSolver solver(net);
    const Burst burst{.node = *net.find_node("E0020"),
                      .coefficient = orifice_coefficient(0.08),
                      .starts = 3.5 * 3600.0,
                      .repaired = 9.25 * 3600.0};
    for (const auto& scenario : {std::optional<Burst>{}, std::optional{burst}}) {
        const auto day = simulate_day(solver, scenario);
        const auto& t = day.totals;
        EXPECT_EQ(t.unconverged_steps, 0);
        EXPECT_NEAR(t.from_reservoirs, t.delivered + t.leaked + t.tank_change, 0.01);
        double covered = 0.0;
        for (const auto& step : day.steps) covered += step.duration;
        EXPECT_NEAR(covered, 86400.0, 1e-6);
    }
}

TEST(Simulation, BurstStartsAndStopsExactlyWhenTold) {
    const auto net = make_town({.columns = 6, .rows = 5});
    HydraulicSolver solver(net);
    const auto node = *net.find_node("A0010");
    const Burst burst{node, orifice_coefficient(0.08), 5400.0, 9000.0};
    const auto day = simulate_day(solver, burst);
    for (const auto& step : day.steps) {
        const bool leaking = step.state.leakage[node] > 0.005;
        EXPECT_EQ(leaking, step.time >= 5400.0 - 1.0 && step.time < 9000.0 - 1.0) << step.time;
    }
}

TEST(Simulation, PumpEnergyMatchesWorkDoneOnTheWater) {
    Network net;
    const auto low = net.add_node({.id = "R", .type = NodeType::Reservoir});
    const auto mid = net.add_node({.id = "J", .base_demand = 0.02});
    std::ignore = net.add_link({.id = "PU",
                                .type = LinkType::Pump,
                                .from = low,
                                .to = mid,
                                .curve = PumpCurve::from_design_point(0.02, 36.0)});
    net.times.duration = 7200.0;
    HydraulicSolver solver(net);
    const auto day = simulate_day(solver, std::nullopt, 0.5);
    // rho g Q H / efficiency, for two hours.
    EXPECT_NEAR(day.totals.pump_energy_kwh, 9.80665 * 0.02 * 36.0 / 0.5 * 2.0, 1e-3);
}

}  // namespace
}  // namespace hyd
