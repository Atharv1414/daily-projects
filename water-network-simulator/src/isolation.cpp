#include "hyd/isolation.hpp"

#include <algorithm>
#include <numeric>
#include <set>

#include "hyd/parallel.hpp"
#include "hyd/simulation.hpp"

namespace hyd {

IsolationPlan find_segments(const Network& net) {
    // Union-find over links followed by nodes. A pipe and the node at its end belong together
    // unless a valve stands between them.
    const auto links = net.links.size();
    std::vector<std::size_t> group(links + net.nodes.size());
    std::iota(group.begin(), group.end(), std::size_t{0});
    const auto root = [&](std::size_t v) {
        while (group[v] != v) v = group[v] = group[group[v]];
        return v;
    };
    std::set<std::pair<std::size_t, std::size_t>> valved;
    for (const auto& v : net.valves) valved.emplace(v.link, v.node);
    for (std::size_t l = 0; l < links; ++l) {
        if (!net.links[l].is_pipe()) continue;
        for (const auto n : {net.links[l].from, net.links[l].to}) {
            if (net.nodes[n].fixed_head() || valved.contains({l, n})) continue;
            group[root(l)] = root(links + n);
        }
    }

    IsolationPlan plan;
    plan.segment_of_link.assign(links, kNone);
    plan.segment_of_node.assign(net.nodes.size(), kNone);
    std::vector<std::size_t> segment_of_root(group.size(), kNone);
    const auto segment_for = [&](std::size_t element) {
        auto& index = segment_of_root[root(element)];
        if (index == kNone) {
            index = plan.segments.size();
            plan.segments.emplace_back();
        }
        return index;
    };
    for (std::size_t l = 0; l < links; ++l) {
        if (!net.links[l].is_pipe()) continue;
        const auto s = segment_for(l);
        plan.segment_of_link[l] = s;
        plan.segments[s].links.push_back(l);
        plan.segments[s].pipe_length += net.links[l].length;
    }
    for (std::size_t n = 0; n < net.nodes.size(); ++n) {
        if (net.nodes[n].fixed_head()) continue;
        const auto s = segment_for(links + n);
        plan.segment_of_node[n] = s;
        plan.segments[s].nodes.push_back(n);
        plan.segments[s].customers += net.nodes[n].customers;
    }
    for (std::size_t v = 0; v < net.valves.size(); ++v) {
        const auto a = plan.segment_of_link[net.valves[v].link];
        const auto b = plan.segment_of_node[net.valves[v].node];
        // A valve with the same section on both sides (round a loop) isolates nothing.
        if (a == b) continue;
        for (const auto s : {a, b}) {
            if (s != kNone) plan.segments[s].valves.push_back(v);
        }
    }
    return plan;
}

void shut_segment(const Network& net, const Segment& segment, Conditions& conditions) {
    for (const auto n : segment.nodes) conditions.out_of_service[n] = 1;
    for (const auto l : segment.links) conditions.gate[l] = FlowGate::Shut;
    for (std::size_t l = 0; l < net.links.size(); ++l) {
        if (conditions.out_of_service[net.links[l].from] ||
            conditions.out_of_service[net.links[l].to]) {
            conditions.gate[l] = FlowGate::Shut;
        }
    }
}

std::vector<OutageImpact> rank_outages(const HydraulicSolver& solver, const IsolationPlan& plan,
                                       double demand_factor, std::size_t threads) {
    const auto& net = solver.network();
    const auto normal = Conditions::from(net, demand_factor);
    auto first = solver;
    const auto baseline = first.solve(normal);
    const double wanted = std::accumulate(normal.demand.begin(), normal.demand.end(), 0.0);

    std::vector<OutageImpact> impacts(plan.segments.size());
    parallel_for(
        plan.segments.size(), threads, [&] { return solver; },
        [&](HydraulicSolver& mine, std::size_t s) {
            const auto& segment = plan.segments[s];
            auto conditions = normal;
            shut_segment(net, segment, conditions);
            auto state = mine.solve(conditions, &baseline);
            if (!state.converged) state = mine.solve(conditions);

            auto& impact = impacts[s];
            impact.segment = s;
            impact.in_segment = segment.customers;
            impact.converged = state.converged;
            impact.unserved = std::max(0.0, wanted - state.total_delivered());
            for (std::size_t n = 0; n < net.nodes.size(); ++n) {
                const auto& node = net.nodes[n];
                if (node.customers == 0 || conditions.out_of_service[n] || baseline.cut_off[n]) {
                    continue;
                }
                if (state.cut_off[n]) {
                    impact.cut_off += node.customers;
                } else if (state.pressure(net, n) < kReferencePressure &&
                           baseline.pressure(net, n) >= kReferencePressure) {
                    impact.low_pressure += node.customers;
                }
            }
        });
    std::ranges::stable_sort(impacts, [](const OutageImpact& a, const OutageImpact& b) {
        return a.affected() > b.affected();
    });
    return impacts;
}

std::vector<SeizedValve> rank_seized_valves(const Network& net, const IsolationPlan& plan) {
    std::vector<SeizedValve> ranked;
    for (std::size_t v = 0; v < net.valves.size(); ++v) {
        const auto a = plan.segment_of_link[net.valves[v].link];
        const auto b = plan.segment_of_node[net.valves[v].node];
        if (a == b || a == kNone || b == kNone) continue;
        const auto [fewer, more] =
            std::minmax(plan.segments[a].customers, plan.segments[b].customers);
        // Either side may be the one needing work, so the harm is what the other side adds.
        ranked.push_back({v, fewer, more});
    }
    std::ranges::stable_sort(ranked, [](const SeizedValve& a, const SeizedValve& b) {
        return a.extra_customers > b.extra_customers;
    });
    return ranked;
}

}  // namespace hyd
