#include "vro/solution.hpp"

#include <algorithm>

namespace vro {

Pence objective(const Instance& inst, const Solution& sol) {
    Pence total = 0;
    for (const auto& r : sol.routes) {
        if (r.empty()) continue;
        total += inst.fleet().van_day + route_arc_cost(inst, r);
    }
    return total + kUnassignedPenalty * static_cast<Pence>(sol.unassigned.size());
}

void normalise(Solution& sol) {
    std::erase_if(sol.routes, [](const auto& r) { return r.empty(); });
    std::sort(sol.unassigned.begin(), sol.unassigned.end());
}

std::vector<std::string> check_solution(const Instance& inst, const Solution& sol) {
    std::vector<std::string> problems;
    std::vector<int> seen(idx(inst.nodes()), 0);
    auto mark = [&](int node, const std::string& where) {
        if (node <= 0 || node >= inst.nodes()) {
            problems.push_back(where + ": unknown node " + std::to_string(node));
            return;
        }
        if (++seen[idx(node)] == 2) {
            problems.push_back("customer " + inst.stop(node).id + " appears more than once");
        }
    };
    int used = 0;
    for (std::size_t r = 0; r < sol.routes.size(); ++r) {
        const auto& route = sol.routes[r];
        const std::string where = "van " + std::to_string(r + 1);
        for (const int node : route) mark(node, where);
        if (route.empty()) continue;
        ++used;
        bool ids_ok = std::all_of(route.begin(), route.end(),
                                  [&](int n) { return n > 0 && n < inst.nodes(); });
        if (!ids_ok) continue;
        const RouteStats s = evaluate_route(inst, route);
        if (s.over_capacity) {
            problems.push_back(where + ": " + std::to_string(s.load) +
                               " parcels exceeds capacity " +
                               std::to_string(inst.fleet().capacity));
        }
        if (s.after_shift) {
            problems.push_back(where + ": back at " + format_hhmm(s.back) +
                               ", after the shift ends");
        }
        Seconds t = inst.fleet().shift_start;
        int prev = 0;
        for (const int node : route) {
            const Stop& st = inst.stop(node);
            const Seconds begin = std::max(t + inst.travel(prev, node), st.ready);
            if (begin > st.due) {
                problems.push_back(where + ": reaches " + st.id + " at " + format_hhmm(begin) +
                                   ", window closed at " + format_hhmm(st.due));
            }
            t = begin + st.service;
            prev = node;
        }
    }
    for (const int node : sol.unassigned) mark(node, "unassigned list");
    for (int node = 1; node < inst.nodes(); ++node) {
        if (seen[idx(node)] == 0)
            problems.push_back("customer " + inst.stop(node).id + " is missing");
    }
    if (used > inst.fleet().vans) {
        problems.push_back(std::to_string(used) + " vans used but only " +
                           std::to_string(inst.fleet().vans) + " available");
    }
    return problems;
}

Kpis compute_kpis(const Instance& inst, const Solution& sol) {
    Kpis k;
    Seconds driving = 0;
    Seconds waiting = 0;
    Seconds service = 0;
    std::int64_t metres = 0;
    for (const auto& r : sol.routes) {
        if (r.empty()) continue;
        const RouteStats s = evaluate_route(inst, r);
        ++k.vans;
        k.served += static_cast<int>(r.size());
        k.parcels += s.load;
        driving += s.driving;
        waiting += s.waiting;
        service += s.service;
        metres += s.metres;
    }
    k.unassigned = static_cast<int>(sol.unassigned.size());
    k.km = static_cast<double>(metres) / 1000.0;
    k.driving_hours = driving / 3600.0;
    k.waiting_hours = waiting / 3600.0;
    k.doorstep_hours = service / 3600.0;
    if (k.vans > 0) {
        k.load_factor = static_cast<double>(k.parcels) / (k.vans * inst.fleet().capacity);
        k.stops_per_van = static_cast<double>(k.served) / k.vans;
    }
    k.objective = objective(inst, sol);
    Pence doorstep = 0;
    for (const auto& r : sol.routes) {
        for (const int node : r) doorstep += inst.service_cost(node);
    }
    k.running_cost = k.objective - kUnassignedPenalty * k.unassigned + doorstep;
    if (k.served > 0) k.cost_per_drop = k.running_cost / k.served;
    return k;
}

}  // namespace vro
