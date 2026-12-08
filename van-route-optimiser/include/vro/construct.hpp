#pragma once

// Building plans: two classic construction heuristics and the insertion routines that the
// large-neighbourhood search reuses to repair a partly destroyed plan.

#include "vro/rng.hpp"
#include "vro/solution.hpp"

namespace vro {

/// Each van drives to the nearest customer it can still serve on time, until none fit.
[[nodiscard]] Solution nearest_neighbour(const Instance& inst);

/// Clarke & Wright parallel savings: start with one van per customer, then merge routes end to
/// start in order of the saving c(0,i) + c(j,0) - c(i,j), keeping only feasible merges. If more
/// routes remain than vans, the least efficient are broken up and re-inserted.
[[nodiscard]] Solution clarke_wright(const Instance& inst);

/// Inserts every unassigned customer, cheapest first, opening a new van when allowed.
/// Customers that fit nowhere stay unassigned.
void greedy_insert(const Instance& inst, Solution& sol);

/// Regret-k insertion: insert first the customer that would lose most if it missed its best
/// route (sum of differences to its k-1 next-best routes). Looks ahead where greedy does not.
void regret_insert(const Instance& inst, Solution& sol, int k);

/// Same as greedy_insert, but each insertion cost is multiplied by a random factor in
/// [1 - noise, 1 + noise]. Diversifies the search without changing the objective.
void noisy_greedy_insert(const Instance& inst, Solution& sol, Rng& rng, double noise);

}  // namespace vro
