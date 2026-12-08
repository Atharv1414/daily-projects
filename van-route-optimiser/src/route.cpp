#include "vro/route.hpp"

#include <algorithm>

namespace vro {

RouteStats evaluate_route(const Instance& inst, std::span<const int> customers) {
    RouteStats s;
    const Fleet& fleet = inst.fleet();
    Seconds t = fleet.shift_start;
    int prev = 0;
    bool first = true;
    for (const int node : customers) {
        const Stop& stop = inst.stop(node);
        const Seconds drive = inst.travel(prev, node);
        const Seconds arrive = t + drive;
        const Seconds begin = std::max(arrive, stop.ready);
        if (first) {
            // Vans leave as late as they can: no point idling outside the first customer's door.
            s.depart = begin - drive;
            first = false;
        } else {
            s.waiting += begin - arrive;
        }
        if (begin > stop.due) {
            s.feasible = false;
            s.lateness += begin - stop.due;
        }
        s.driving += drive;
        s.service += stop.service;
        s.metres += inst.metres(prev, node);
        s.arc_cost += inst.arc(prev, node);
        s.load += stop.demand;
        t = begin + stop.service;
        prev = node;
    }
    if (first) s.depart = fleet.shift_start;
    s.driving += inst.travel(prev, 0);
    s.metres += inst.metres(prev, 0);
    s.arc_cost += inst.arc(prev, 0);
    s.back = t + inst.travel(prev, 0);
    if (s.back > fleet.shift_end) {
        s.feasible = false;
        s.after_shift = true;
        s.lateness += s.back - fleet.shift_end;
    }
    if (s.load > fleet.capacity) {
        s.feasible = false;
        s.over_capacity = true;
    }
    return s;
}

Pence route_arc_cost(const Instance& inst, std::span<const int> customers) {
    Pence cost = 0;
    int prev = 0;
    for (const int node : customers) {
        cost += inst.arc(prev, node);
        prev = node;
    }
    return cost + inst.arc(prev, 0);
}

void Schedule::rebuild(const Instance& inst, std::span<const int> customers) {
    path_.assign(1, 0);
    path_.insert(path_.end(), customers.begin(), customers.end());
    path_.push_back(0);
    const std::size_t len = path_.size();
    start_.assign(len, 0);
    latest_.assign(len, 0);
    load_ = 0;
    feasible_ = true;

    start_[0] = inst.fleet().shift_start;
    for (std::size_t k = 1; k < len; ++k) {
        const int prev = path_[k - 1];
        const int node = path_[k];
        const Seconds arrive = start_[k - 1] + inst.stop(prev).service + inst.travel(prev, node);
        start_[k] = std::max(arrive, inst.stop(node).ready);
        load_ += inst.stop(node).demand;
        if (start_[k] > inst.stop(node).due) feasible_ = false;
    }
    if (load_ > inst.fleet().capacity) feasible_ = false;

    latest_[len - 1] = inst.fleet().shift_end;
    for (std::size_t k = len - 1; k-- > 0;) {
        const int node = path_[k];
        const int next = path_[k + 1];
        latest_[k] = std::min(inst.stop(node).due,
                              latest_[k + 1] - inst.travel(node, next) - inst.stop(node).service);
    }
}

bool Schedule::can_insert(const Instance& inst, int u, std::size_t pos) const {
    if (!feasible_) return false;
    const Stop& su = inst.stop(u);
    if (load_ + su.demand > inst.fleet().capacity) return false;
    const int a = path_[pos];
    const int b = path_[pos + 1];
    const Seconds arrive_u = start_[pos] + inst.stop(a).service + inst.travel(a, u);
    const Seconds begin_u = std::max(arrive_u, su.ready);
    if (begin_u > su.due) return false;
    const Seconds arrive_b = begin_u + su.service + inst.travel(u, b);
    const Seconds begin_b = std::max(arrive_b, inst.stop(b).ready);
    return begin_b <= latest_[pos + 1];
}

Pence Schedule::insertion_delta(const Instance& inst, int u, std::size_t pos) const {
    const int a = path_[pos];
    const int b = path_[pos + 1];
    return inst.arc(a, u) + inst.arc(u, b) - inst.arc(a, b);
}

}  // namespace vro
