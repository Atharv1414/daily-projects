#pragma once

// Top-level entry points: parallel multi-start ALNS and an exact solver for tiny instances.

#include <optional>
#include <stop_token>

#include "vro/alns.hpp"

namespace vro {

struct ParallelResult {
    AlnsResult best;
    int best_worker = 0;
    std::vector<Pence> worker_costs;
    int total_iterations = 0;
    double seconds = 0.0;
};

/// Runs `threads` independent ALNS searches from the same start, each with its own seed
/// (config.seed + worker), on std::jthread workers. Returns the cheapest plan; ties go to the
/// lowest worker so the answer does not depend on thread timing. Each worker runs the full
/// iteration budget: more threads buy a better expected result, not a faster one.
[[nodiscard]] ParallelResult solve_parallel(const Instance& inst, const Solution& initial,
                                            const AlnsConfig& config, int threads,
                                            std::stop_token stop = {});

/// Exhaustive optimum for up to 8 customers: best route for every subset (all orders), then
/// the best partition into at most `vans` routes, allowing customers to be left out at the
/// unassigned penalty. Used as a test oracle for the heuristics.
[[nodiscard]] std::optional<Solution> solve_exact(const Instance& inst);

}  // namespace vro
