#include "vro/alns.hpp"

#include <algorithm>
#include <cmath>
#include <cstdlib>

#include "vro/construct.hpp"

namespace vro {

const char* destroy_name(Destroy d) {
    switch (d) {
        case Destroy::Random:
            return "random";
        case Destroy::Worst:
            return "worst";
        case Destroy::Related:
            return "related";
        case Destroy::Route:
            return "route";
    }
    return "?";
}

const char* repair_name(Repair r) {
    switch (r) {
        case Repair::Greedy:
            return "greedy";
        case Repair::Regret2:
            return "regret-2";
        case Repair::Regret3:
            return "regret-3";
        case Repair::Noisy:
            return "noisy greedy";
    }
    return "?";
}

namespace {

std::vector<int> assigned_customers(const Solution& sol) {
    std::vector<int> out;
    for (const auto& r : sol.routes) out.insert(out.end(), r.begin(), r.end());
    std::sort(out.begin(), out.end());
    return out;
}

void remove_marked(Solution& sol, const std::vector<bool>& marked) {
    for (auto& r : sol.routes) {
        for (const int v : r) {
            if (marked[idx(v)]) sol.unassigned.push_back(v);
        }
        std::erase_if(r, [&](int v) { return marked[idx(v)]; });
    }
    std::erase_if(sol.routes, [](const auto& r) { return r.empty(); });
}

/// Picks from a list sorted best-first, biased towards the front: rank = floor(y^power * size).
std::size_t biased_pick(Rng& rng, std::size_t size, double power) {
    const auto pick =
        static_cast<std::size_t>(std::pow(rng.uniform(), power) * static_cast<double>(size));
    return std::min(pick, size - 1);
}

/// How similar two customers are (lower = more related): close together, similar windows,
/// similar loads. Removing related customers together gives repair room to reshuffle them.
double relatedness(const Instance& inst, int i, int j, double max_metres, double horizon,
                   double max_demand) {
    const Stop& a = inst.stop(i);
    const Stop& b = inst.stop(j);
    return 9.0 * static_cast<double>(inst.metres(i, j)) / max_metres +
           3.0 * std::abs(a.ready - b.ready) / horizon +
           2.0 * std::abs(a.demand - b.demand) / max_demand;
}

std::size_t roulette(Rng& rng, const OperatorStats* ops, int count) {
    double total = 0.0;
    for (int i = 0; i < count; ++i) total += ops[i].weight;
    double x = rng.uniform() * total;
    for (int i = 0; i < count; ++i) {
        x -= ops[i].weight;
        if (x < 0.0) return idx(i);
    }
    return idx(count - 1);
}

}  // namespace

void destroy(const Instance& inst, Solution& sol, Destroy kind, int count, Rng& rng) {
    std::vector<int> assigned = assigned_customers(sol);
    if (assigned.empty() || count <= 0) return;
    const auto want = std::min(idx(count), assigned.size());
    std::vector<bool> marked(idx(inst.nodes()), false);

    switch (kind) {
        case Destroy::Random: {
            rng.shuffle(assigned);
            for (std::size_t i = 0; i < want; ++i) marked[idx(assigned[i])] = true;
            break;
        }
        case Destroy::Worst: {
            // Customers whose detour costs most. Randomised so the same few are not always picked.
            std::vector<std::pair<Pence, int>> gain;
            for (const auto& r : sol.routes) {
                for (std::size_t p = 0; p < r.size(); ++p) {
                    const int prev = p == 0 ? 0 : r[p - 1];
                    const int next = p + 1 == r.size() ? 0 : r[p + 1];
                    Pence g = inst.arc(prev, r[p]) + inst.arc(r[p], next) - inst.arc(prev, next);
                    if (r.size() == 1) g += inst.fleet().van_day;
                    gain.emplace_back(g, r[p]);
                }
            }
            std::sort(gain.begin(), gain.end(), [](const auto& a, const auto& b) {
                return a.first != b.first ? a.first > b.first : a.second < b.second;
            });
            for (std::size_t i = 0; i < want; ++i) {
                const std::size_t k = biased_pick(rng, gain.size(), 3.0);
                marked[idx(gain[k].second)] = true;
                gain.erase(gain.begin() + static_cast<std::ptrdiff_t>(k));
            }
            break;
        }
        case Destroy::Related: {
            double max_metres = 1.0;
            int max_demand = 1;
            for (const int i : assigned) {
                max_metres = std::max(max_metres, static_cast<double>(inst.metres(0, i)) * 2.0);
                max_demand = std::max(max_demand, inst.stop(i).demand);
            }
            const double horizon = std::max(
                1.0, static_cast<double>(inst.fleet().shift_end - inst.fleet().shift_start));
            std::vector<int> removed{assigned[rng.index(assigned.size())]};
            marked[idx(removed[0])] = true;
            std::vector<std::pair<double, int>> candidates;
            while (removed.size() < want) {
                const int seed = removed[rng.index(removed.size())];
                candidates.clear();
                for (const int j : assigned) {
                    if (marked[idx(j)]) continue;
                    candidates.emplace_back(
                        relatedness(inst, seed, j, max_metres, horizon, max_demand), j);
                }
                if (candidates.empty()) break;
                std::sort(candidates.begin(), candidates.end());
                const int pick = candidates[biased_pick(rng, candidates.size(), 6.0)].second;
                marked[idx(pick)] = true;
                removed.push_back(pick);
            }
            break;
        }
        case Destroy::Route: {
            // Empty the smaller of two random vans: the only operator that directly attacks the
            // biggest cost, the van day rate.
            const std::size_t a = rng.index(sol.routes.size());
            const std::size_t b = rng.index(sol.routes.size());
            const std::size_t r = sol.routes[a].size() <= sol.routes[b].size() ? a : b;
            for (const int v : sol.routes[r]) marked[idx(v)] = true;
            break;
        }
    }
    remove_marked(sol, marked);
}

void repair(const Instance& inst, Solution& sol, Repair kind, Rng& rng) {
    switch (kind) {
        case Repair::Greedy:
            greedy_insert(inst, sol);
            break;
        case Repair::Regret2:
            regret_insert(inst, sol, 2);
            break;
        case Repair::Regret3:
            regret_insert(inst, sol, 3);
            break;
        case Repair::Noisy:
            noisy_greedy_insert(inst, sol, rng, 0.15);
            break;
    }
}

AlnsResult run_alns(const Instance& inst, Solution initial, const AlnsConfig& config,
                    std::stop_token stop) {
    using Clock = std::chrono::steady_clock;
    const auto t0 = Clock::now();
    Rng rng(config.seed);
    AlnsResult out;

    Solution current = std::move(initial);
    if (!current.unassigned.empty()) greedy_insert(inst, current);
    normalise(current);
    Pence current_cost = objective(inst, current);
    out.best = current;
    out.cost = current_cost;
    out.stats.best_trace.emplace_back(0, out.cost);

    const int iterations = std::max(0, config.iterations);
    // Temperatures chosen so that a plan `start_worse` worse is accepted with probability 0.5 at
    // the start and `end_worse` worse at the end, scaled to this instance's cost.
    const double scale = static_cast<double>(std::max<Pence>(current_cost, 1));
    double temperature = config.start_worse * scale / std::log(2.0);
    const double end_temperature = config.end_worse * scale / std::log(2.0);
    const double cooling =
        iterations > 0 ? std::pow(end_temperature / temperature, 1.0 / iterations) : 1.0;

    double d_score[kDestroyKinds] = {};
    double r_score[kRepairKinds] = {};
    int d_used[kDestroyKinds] = {};
    int r_used[kRepairKinds] = {};
    const int customers = inst.customers();
    const int upper = std::max(
        config.min_remove,
        std::min(config.max_remove, static_cast<int>(config.max_remove_fraction * customers)));

    for (int it = 1; it <= iterations; ++it) {
        if (stop.stop_requested()) break;
        if (config.time_limit.count() > 0 && Clock::now() - t0 >= config.time_limit) break;
        out.stats.iterations = it;

        const std::size_t d = roulette(rng, out.stats.destroy, kDestroyKinds);
        const std::size_t r = roulette(rng, out.stats.repair, kRepairKinds);
        const int q = rng.uniform_int(std::min(config.min_remove, upper), upper);

        Solution candidate = current;
        destroy(inst, candidate, static_cast<Destroy>(d), q, rng);
        repair(inst, candidate, static_cast<Repair>(r), rng);
        normalise(candidate);
        Pence cost = objective(inst, candidate);

        double score = 0.0;
        if (cost < out.cost) {
            if (config.polish_new_best) {
                (void)improve(inst, candidate, rng);
                cost = objective(inst, candidate);
            }
            out.best = candidate;
            out.cost = cost;
            out.stats.best_trace.emplace_back(it, cost);
            ++out.stats.new_best;
            ++out.stats.destroy[d].new_best;
            ++out.stats.repair[r].new_best;
            score = 33.0;
        } else if (cost < current_cost) {
            score = 9.0;
            ++out.stats.improved_current;
        } else if (cost > current_cost &&
                   rng.uniform() <
                       std::exp(-static_cast<double>(cost - current_cost) / temperature)) {
            score = 13.0;
        }
        if (score > 0.0) {
            current = std::move(candidate);
            current_cost = cost;
            ++out.stats.accepted;
        }

        ++out.stats.destroy[d].used;
        ++out.stats.repair[r].used;
        ++d_used[d];
        ++r_used[r];
        d_score[d] += score;
        r_score[r] += score;
        temperature *= cooling;

        if (it % std::max(1, config.segment) == 0) {
            auto update = [&](OperatorStats* ops, double* scores, int* used, int count) {
                for (int i = 0; i < count; ++i) {
                    if (used[i] > 0) {
                        ops[i].weight = (1.0 - config.reaction) * ops[i].weight +
                                        config.reaction * scores[i] / used[i];
                    }
                    ops[i].weight = std::max(ops[i].weight, 0.05);  // never starve an operator
                    scores[i] = 0.0;
                    used[i] = 0;
                }
            };
            update(out.stats.destroy, d_score, d_used, kDestroyKinds);
            update(out.stats.repair, r_score, r_used, kRepairKinds);
        }
    }
    out.stats.seconds = std::chrono::duration<double>(Clock::now() - t0).count();
    return out;
}

}  // namespace vro
