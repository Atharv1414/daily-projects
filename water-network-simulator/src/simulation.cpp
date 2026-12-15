#include "hyd/simulation.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <utility>

namespace hyd {

namespace {

constexpr double kLevelTolerance = 1e-4;
constexpr double kSecondsPerHour = 3600.0;
constexpr double kWaterWeight = 9.80665;  // kN per m3, so flow * head * this is kW

FlowGate gate_for(const Link& link, bool running, std::size_t node, FlowGate current, bool full) {
    if (!running) return FlowGate::Shut;
    // A full tank may only drain, an empty one may only fill.
    const bool may_enter = !full;
    const auto wanted =
        (link.to == node) == may_enter ? FlowGate::ForwardOnly : FlowGate::ReverseOnly;
    return current == FlowGate::Both || current == wanted ? wanted : FlowGate::Shut;
}

}  // namespace

double orifice_coefficient(double hole_diameter) {
    return 0.6 * std::numbers::pi * hole_diameter * hole_diameter / 4.0 * std::sqrt(2.0 * 9.80665);
}

DayResult simulate_day(HydraulicSolver& solver, const std::optional<Burst>& burst,
                       double pump_efficiency) {
    const auto& net = solver.network();
    DayResult day;
    std::vector<double> level(net.nodes.size(), 0.0);
    std::vector<std::size_t> tanks;
    for (std::size_t n = 0; n < net.nodes.size(); ++n) {
        if (net.nodes[n].type == NodeType::Tank) {
            tanks.push_back(n);
            level[n] = net.nodes[n].init_level;
        }
    }
    std::vector<char> running;
    for (const auto& link : net.links) running.push_back(link.status == LinkStatus::Open);

    double now = 0.0;
    while (now < net.times.duration - 1e-6) {
        for (const auto& c : net.controls) {
            const bool triggered = c.when_above ? level[c.tank] >= c.level - kLevelTolerance
                                                : level[c.tank] <= c.level + kLevelTolerance;
            if (triggered) running[c.link] = c.action == LinkStatus::Open;
        }

        auto conditions = Conditions::at_time(net, now);
        for (std::size_t l = 0; l < net.links.size(); ++l) {
            conditions.gate[l] = running[l] ? FlowGate::Both : FlowGate::Shut;
        }
        for (const auto t : tanks) {
            const auto& tank = net.nodes[t];
            conditions.head[t] = tank.elevation + level[t];
            const bool full = level[t] >= tank.max_level - kLevelTolerance;
            const bool empty = level[t] <= tank.min_level + kLevelTolerance;
            if (!full && !empty) continue;
            for (std::size_t l = 0; l < net.links.size(); ++l) {
                const auto& link = net.links[l];
                if (link.from != t && link.to != t) continue;
                conditions.gate[l] = gate_for(link, running[l], t, conditions.gate[l], full);
            }
        }
        const bool leaking = burst && now >= burst->starts - 1e-6 && now < burst->repaired - 1e-6;
        if (leaking) conditions.leak[burst->node] += burst->coefficient;

        const auto* previous = day.steps.empty() ? nullptr : &day.steps.back().state;
        auto state = solver.solve(conditions, previous);
        if (!state.converged && previous != nullptr) state = solver.solve(conditions);

        double step = std::min(net.times.hydraulic_step, net.times.duration - now);
        const double pattern = net.times.pattern_step;
        step = std::min(step, (std::floor((now + 1e-6) / pattern) + 1.0) * pattern - now);
        if (burst) {
            for (const double event : {burst->starts, burst->repaired}) {
                if (event > now + 1e-6) step = std::min(step, event - now);
            }
        }
        std::vector<double> rise(net.nodes.size(), 0.0);  // m/s
        for (const auto t : tanks) {
            double inflow = 0.0;
            for (std::size_t l = 0; l < net.links.size(); ++l) {
                if (net.links[l].to == t) inflow += state.flow[l];
                if (net.links[l].from == t) inflow -= state.flow[l];
            }
            rise[t] = inflow / net.nodes[t].tank_area();
            const auto stop_at = [&](double target) {
                const double distance = target - level[t];
                if (std::abs(distance) <= kLevelTolerance || std::abs(rise[t]) < 1e-12) return;
                const double wait = distance / rise[t];
                if (wait > 0.0) step = std::min(step, std::max(wait, 1.0));
            };
            stop_at(net.nodes[t].max_level);
            stop_at(net.nodes[t].min_level);
            for (const auto& c : net.controls) {
                if (c.tank == t) stop_at(c.level);
            }
        }

        auto& totals = day.totals;
        totals.unconverged_steps += state.converged ? 0 : 1;
        totals.delivered += state.total_delivered() * step;
        totals.leaked += state.total_leakage() * step;
        for (std::size_t n = 0; n < net.nodes.size(); ++n) {
            const auto& node = net.nodes[n];
            if (node.type == NodeType::Junction) {
                totals.requested += conditions.demand[n] * step;
                if (state.pressure(net, n) < kReferencePressure) {
                    totals.low_pressure_property_hours += node.customers * step / kSecondsPerHour;
                }
            }
        }
        for (std::size_t l = 0; l < net.links.size(); ++l) {
            const auto& link = net.links[l];
            const double volume = state.flow[l] * step;
            if (net.nodes[link.from].type == NodeType::Reservoir) totals.from_reservoirs += volume;
            if (net.nodes[link.to].type == NodeType::Reservoir) totals.from_reservoirs -= volume;
            if (link.type == LinkType::Pump && state.flow[l] > 0.0) {
                const double lift = state.head[link.to] - state.head[link.from];
                totals.pump_energy_kwh +=
                    kWaterWeight * volume * lift / pump_efficiency / kSecondsPerHour;
            }
        }
        day.steps.push_back({now, step, level, running, std::move(state)});
        for (const auto t : tanks) {
            const double change = rise[t] * step;
            totals.tank_change += change * net.nodes[t].tank_area();
            level[t] += change;
        }
        now += step;
    }
    return day;
}

}  // namespace hyd
