#pragma once

// Local search over five neighbourhoods, restricted to moves that create an edge between a
// customer and one of its k nearest neighbours (granular search, Toth & Vigo 2003).

#include "vro/rng.hpp"
#include "vro/solution.hpp"

namespace vro {

enum class Move { Relocate, OrOpt, Swap, TwoOpt, TwoOptStar };
inline constexpr int kMoveKinds = 5;

[[nodiscard]] const char* move_name(Move m);

struct LocalSearchOptions {
    int max_passes = 50;
    int neighbours = 15;  ///< how many of each customer's nearest neighbours to try
};

struct LocalSearchStats {
    int passes = 0;
    int moves[kMoveKinds] = {};
    Pence gained = 0;
    [[nodiscard]] int total_moves() const;
};

/// First-improvement descent. Each candidate move is priced in O(1) from arc costs; only
/// improving moves are rebuilt and checked for capacity and time windows. Never makes the plan
/// worse and never makes a feasible plan infeasible.
LocalSearchStats improve(const Instance& inst, Solution& sol, Rng& rng,
                         const LocalSearchOptions& options = {});

}  // namespace vro
