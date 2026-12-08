#pragma once

// A plan for the day: one customer list per van used, plus the customers left undelivered.

#include <string>
#include <vector>

#include "vro/route.hpp"

namespace vro {

/// Cost of failing a delivery today: a redelivery, a complaint and possibly a refund. High enough
/// that the solver always prefers serving a customer if any feasible route exists.
constexpr Pence kUnassignedPenalty = 100000;  // £1,000

struct Solution {
    std::vector<std::vector<int>> routes;
    std::vector<int> unassigned;
};

/// Arc costs + van day rates + penalties. Doorstep time is constant across plans and excluded.
[[nodiscard]] Pence objective(const Instance& inst, const Solution& sol);

/// Drops empty routes and sorts the unassigned list, so equal plans compare equal.
void normalise(Solution& sol);

/// Independent check of a plan: every customer exactly once, no unknown ids, fleet size,
/// capacity, time windows and shift length. Empty when the plan is valid.
[[nodiscard]] std::vector<std::string> check_solution(const Instance& inst, const Solution& sol);

struct Kpis {
    int vans = 0;
    int served = 0;
    int unassigned = 0;
    int parcels = 0;
    double km = 0.0;
    double driving_hours = 0.0;
    double waiting_hours = 0.0;
    double doorstep_hours = 0.0;
    double load_factor = 0.0;  ///< parcels carried / capacity of the vans used
    double stops_per_van = 0.0;
    Pence objective = 0;
    Pence running_cost = 0;  ///< what the day actually costs: vans, km, driver time
    Pence cost_per_drop = 0;
};

[[nodiscard]] Kpis compute_kpis(const Instance& inst, const Solution& sol);

}  // namespace vro
