#pragma once

// Adaptive Large Neighbourhood Search (Ropke & Pisinger, 2006): repeatedly remove part of the
// plan with one of several "destroy" operators and rebuild it with a "repair" operator. Operators
// that keep producing good plans are chosen more often. Simulated-annealing acceptance lets the
// search climb out of local optima early on and settles down towards the end.

#include <chrono>
#include <cstdint>
#include <stop_token>
#include <string>
#include <utility>
#include <vector>

#include "vro/local_search.hpp"
#include "vro/rng.hpp"
#include "vro/solution.hpp"

namespace vro {

enum class Destroy { Random, Worst, Related, Route };
enum class Repair { Greedy, Regret2, Regret3, Noisy };
inline constexpr int kDestroyKinds = 4;
inline constexpr int kRepairKinds = 4;

[[nodiscard]] const char* destroy_name(Destroy d);
[[nodiscard]] const char* repair_name(Repair r);

struct AlnsConfig {
    int iterations = 5000;
    std::uint64_t seed = 1;
    int min_remove = 4;
    double max_remove_fraction = 0.15;
    int max_remove = 50;
    /// Start temperature: a plan this fraction worse is accepted with probability 1/2.
    double start_worse = 0.01;
    double end_worse = 0.0002;
    int segment = 100;                        ///< iterations between operator weight updates
    double reaction = 0.15;                   ///< how fast weights follow recent scores
    bool polish_new_best = true;              ///< run local search on every new best plan
    std::chrono::milliseconds time_limit{0};  ///< 0 = no wall-clock limit
};

struct OperatorStats {
    int used = 0;
    int new_best = 0;
    double weight = 1.0;
};

struct AlnsStats {
    int iterations = 0;
    int accepted = 0;
    int improved_current = 0;
    int new_best = 0;
    double seconds = 0.0;
    OperatorStats destroy[kDestroyKinds];
    OperatorStats repair[kRepairKinds];
    std::vector<std::pair<int, Pence>> best_trace;  ///< (iteration, best objective)
};

struct AlnsResult {
    Solution best;
    Pence cost = 0;
    AlnsStats stats;
};

/// Removes `count` customers chosen by the operator and appends them to sol.unassigned.
void destroy(const Instance& inst, Solution& sol, Destroy kind, int count, Rng& rng);
void repair(const Instance& inst, Solution& sol, Repair kind, Rng& rng);

/// Runs ALNS from `initial`. Deterministic for a given seed and iteration budget; a time limit or
/// a stop request ends the run early with the best plan found so far.
[[nodiscard]] AlnsResult run_alns(const Instance& inst, Solution initial, const AlnsConfig& config,
                                  std::stop_token stop = {});

}  // namespace vro
