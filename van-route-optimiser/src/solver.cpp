#include "vro/solver.hpp"

#include <algorithm>
#include <bit>
#include <chrono>
#include <limits>
#include <thread>

namespace vro {

ParallelResult solve_parallel(const Instance& inst, const Solution& initial,
                              const AlnsConfig& config, int threads, std::stop_token stop) {
    const auto t0 = std::chrono::steady_clock::now();
    const int workers = std::max(1, threads);
    std::vector<AlnsResult> results(idx(workers));
    {
        std::vector<std::jthread> pool;
        pool.reserve(idx(workers));
        for (int w = 0; w < workers; ++w) {
            // The caller's token is passed straight through. The jthread's own token is not
            // used: a jthread requests stop on itself when it is destroyed, which would end
            // every worker as soon as the pool goes out of scope.
            pool.emplace_back([&, w] {
                AlnsConfig cfg = config;
                cfg.seed = config.seed + static_cast<std::uint64_t>(w);
                results[idx(w)] = run_alns(inst, initial, cfg, stop);
            });
        }
    }  // jthreads join here

    ParallelResult out;
    for (int w = 0; w < workers; ++w) {
        const auto& r = results[idx(w)];
        out.worker_costs.push_back(r.cost);
        out.total_iterations += r.stats.iterations;
        if (w == 0 || r.cost < results[idx(out.best_worker)].cost) out.best_worker = w;
    }
    out.best = std::move(results[idx(out.best_worker)]);
    out.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    return out;
}

std::optional<Solution> solve_exact(const Instance& inst) {
    const int n = inst.customers();
    if (n > 8) return std::nullopt;
    const unsigned full = (1U << static_cast<unsigned>(n)) - 1U;
    constexpr Pence kInf = std::numeric_limits<Pence>::max() / 4;

    // Best single route for each subset of customers (bit i = customer i + 1).
    std::vector<Pence> route_cost(full + 1, kInf);
    std::vector<std::vector<int>> route_order(full + 1);
    route_cost[0] = 0;
    std::vector<int> perm;
    for (unsigned mask = 1; mask <= full; ++mask) {
        perm.clear();
        for (int i = 0; i < n; ++i) {
            if (mask & (1U << static_cast<unsigned>(i))) perm.push_back(i + 1);
        }
        do {
            const RouteStats s = evaluate_route(inst, perm);
            if (s.feasible) {
                const Pence c = s.arc_cost + inst.fleet().van_day;
                if (c < route_cost[mask]) {
                    route_cost[mask] = c;
                    route_order[mask] = perm;
                }
            }
        } while (std::next_permutation(perm.begin(), perm.end()));
    }

    // best[v][mask]: cheapest way to serve exactly `mask` with at most v vans.
    const int vans = std::min(inst.fleet().vans, n);
    std::vector<std::vector<Pence>> best(idx(vans) + 1, std::vector<Pence>(full + 1, kInf));
    std::vector<std::vector<unsigned>> choice(idx(vans) + 1, std::vector<unsigned>(full + 1, 0));
    for (auto& row : best) row[0] = 0;
    for (int v = 1; v <= vans; ++v) {
        for (unsigned mask = 1; mask <= full; ++mask) {
            best[idx(v)][mask] = best[idx(v - 1)][mask];
            const unsigned low = mask & (~mask + 1U);  // the route containing the lowest customer
            for (unsigned sub = mask; sub > 0; sub = (sub - 1) & mask) {
                if (!(sub & low) || route_cost[sub] >= kInf) continue;
                const Pence rest = best[idx(v - 1)][mask ^ sub];
                if (rest >= kInf) continue;
                if (route_cost[sub] + rest < best[idx(v)][mask]) {
                    best[idx(v)][mask] = route_cost[sub] + rest;
                    choice[idx(v)][mask] = sub;
                }
            }
        }
    }

    Pence best_total = kInf;
    unsigned best_mask = 0;
    for (unsigned mask = 0; mask <= full; ++mask) {
        if (best[idx(vans)][mask] >= kInf) continue;
        const int missing = n - std::popcount(mask);
        const Pence total = best[idx(vans)][mask] + kUnassignedPenalty * missing;
        if (total < best_total) {
            best_total = total;
            best_mask = mask;
        }
    }

    Solution sol;
    unsigned mask = best_mask;
    for (int v = vans; v > 0 && mask != 0; --v) {
        const unsigned sub = choice[idx(v)][mask];
        if (sub == 0) continue;  // this many vans were not needed; same value one level down
        sol.routes.push_back(route_order[sub]);
        mask ^= sub;
    }
    for (int i = 0; i < n; ++i) {
        if (!(best_mask & (1U << static_cast<unsigned>(i)))) sol.unassigned.push_back(i + 1);
    }
    normalise(sol);
    return sol;
}

}  // namespace vro
