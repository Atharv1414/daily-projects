#include "vro/construct.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <tuple>

namespace vro {

namespace {

constexpr Pence kInf = std::numeric_limits<Pence>::max() / 4;
/// Stand-in cost for "no k-th option" in regret calculations: customers with few options
/// left are inserted first, before those options disappear.
constexpr Pence kMissing = 1'000'000'000;

struct Option {
    Pence cost = kInf;
    std::size_t pos = 0;
};

Option best_in_route(const Instance& inst, const Schedule& s, int u) {
    Option best;
    for (std::size_t pos = 0; pos <= s.size(); ++pos) {
        if (!s.can_insert(inst, u, pos)) continue;
        const Pence d = s.insertion_delta(inst, u, pos);
        if (d < best.cost) best = {d, pos};
    }
    return best;
}

/// The shared insertion engine behind greedy, regret and noisy insertion. Best insertion costs
/// are cached per (customer, route); after an insertion only that route's column is recomputed,
/// which turns O(U^2 * N) work per repair into roughly O(U * N).
void insertion_engine(const Instance& inst, Solution& sol, int regret_k, Rng* rng, double noise) {
    std::erase_if(sol.routes, [](const auto& r) { return r.empty(); });
    std::vector<int> pending = std::move(sol.unassigned);
    sol.unassigned.clear();
    std::sort(pending.begin(), pending.end());
    if (pending.empty()) return;

    std::vector<Schedule> sched;
    sched.reserve(sol.routes.size() + idx(inst.fleet().vans));
    for (const auto& r : sol.routes) sched.emplace_back(inst, r);

    auto jitter = [&](Pence cost) -> Pence {
        if (rng == nullptr || noise <= 0.0 || cost >= kInf) return cost;
        const double f = 1.0 + noise * (2.0 * rng->uniform() - 1.0);
        return static_cast<Pence>(std::llround(static_cast<double>(cost) * f));
    };

    const std::size_t m = pending.size();
    std::vector<std::vector<Option>> table(m);
    std::vector<Pence> open_cost(m, kInf);
    std::vector<bool> alive(m, true);
    for (std::size_t i = 0; i < m; ++i) {
        const int u = pending[i];
        const int solo[] = {u};
        if (evaluate_route(inst, solo).feasible) {
            open_cost[i] = jitter(inst.fleet().van_day + inst.arc(0, u) + inst.arc(u, 0));
        }
        table[i].reserve(sched.capacity());
        for (const auto& s : sched) {
            Option o = best_in_route(inst, s, u);
            o.cost = jitter(o.cost);
            table[i].push_back(o);
        }
    }

    std::vector<Pence> costs;
    for (std::size_t remaining = m; remaining > 0;) {
        const bool can_open = static_cast<int>(sol.routes.size()) < inst.fleet().vans;
        std::size_t chosen = m;
        Pence chosen_best = kInf;
        Pence chosen_regret = -1;
        int chosen_route = -1;  // -1 = open a new van
        for (std::size_t i = 0; i < m; ++i) {
            if (!alive[i]) continue;
            costs.clear();
            Pence best = kInf;
            int best_route = -2;
            for (std::size_t r = 0; r < table[i].size(); ++r) {
                const Pence c = table[i][r].cost;
                if (c >= kInf) continue;
                costs.push_back(c);
                if (c < best) {
                    best = c;
                    best_route = static_cast<int>(r);
                }
            }
            if (can_open && open_cost[i] < kInf) {
                costs.push_back(open_cost[i]);
                if (open_cost[i] < best) {
                    best = open_cost[i];
                    best_route = -1;
                }
            }
            if (best_route == -2) {  // fits nowhere, now or later: routes only get fuller
                alive[i] = false;
                sol.unassigned.push_back(pending[i]);
                --remaining;
                continue;
            }
            Pence regret = 0;
            if (regret_k > 1) {
                const std::size_t k = idx(regret_k);
                if (costs.size() > k) {
                    std::nth_element(costs.begin(), costs.begin() + static_cast<std::ptrdiff_t>(k),
                                     costs.end());
                }
                std::sort(costs.begin(),
                          costs.begin() + static_cast<std::ptrdiff_t>(std::min(k, costs.size())));
                for (std::size_t j = 1; j < k; ++j) {
                    regret += (j < costs.size() ? costs[j] : kMissing) - costs[0];
                }
            }
            const bool better =
                regret_k > 1
                    ? std::tie(regret, chosen_best) > std::tie(chosen_regret, best) || chosen == m
                    : best < chosen_best || chosen == m;
            if (better) {
                chosen = i;
                chosen_best = best;
                chosen_regret = regret;
                chosen_route = best_route;
            }
        }
        if (chosen == m) break;

        const int u = pending[chosen];
        alive[chosen] = false;
        --remaining;
        if (chosen_route == -1) {
            sol.routes.push_back({u});
            sched.emplace_back(inst, sol.routes.back());
            for (std::size_t i = 0; i < m; ++i) {
                if (!alive[i]) continue;
                Option o = best_in_route(inst, sched.back(), pending[i]);
                o.cost = jitter(o.cost);
                table[i].push_back(o);
            }
        } else {
            const auto r = idx(chosen_route);
            auto& route = sol.routes[r];
            route.insert(route.begin() + static_cast<std::ptrdiff_t>(table[chosen][r].pos), u);
            sched[r].rebuild(inst, route);
            for (std::size_t i = 0; i < m; ++i) {
                if (!alive[i]) continue;
                Option o = best_in_route(inst, sched[r], pending[i]);
                o.cost = jitter(o.cost);
                table[i][r] = o;
            }
        }
    }
    std::sort(sol.unassigned.begin(), sol.unassigned.end());
}

}  // namespace

void greedy_insert(const Instance& inst, Solution& sol) {
    insertion_engine(inst, sol, 1, nullptr, 0.0);
}

void regret_insert(const Instance& inst, Solution& sol, int k) {
    insertion_engine(inst, sol, std::max(2, k), nullptr, 0.0);
}

void noisy_greedy_insert(const Instance& inst, Solution& sol, Rng& rng, double noise) {
    insertion_engine(inst, sol, 1, &rng, noise);
}

Solution nearest_neighbour(const Instance& inst) {
    Solution sol;
    const Fleet& fleet = inst.fleet();
    std::vector<bool> done(idx(inst.nodes()), false);
    int left = inst.customers();
    while (left > 0 && static_cast<int>(sol.routes.size()) < fleet.vans) {
        std::vector<int> route;
        Seconds t = fleet.shift_start;
        int prev = 0;
        int load = 0;
        for (;;) {
            int best = -1;
            Seconds best_gap = std::numeric_limits<Seconds>::max();
            for (int v = 1; v < inst.nodes(); ++v) {
                if (done[idx(v)]) continue;
                const Stop& s = inst.stop(v);
                if (load + s.demand > fleet.capacity) continue;
                const Seconds begin = std::max(t + inst.travel(prev, v), s.ready);
                if (begin > s.due) continue;
                if (begin + s.service + inst.travel(v, 0) > fleet.shift_end) continue;
                // Time-oriented nearest neighbour: driving plus waiting, so a close customer
                // whose window opens in three hours is not "near".
                const Seconds gap = begin - t;
                if (gap < best_gap) {
                    best_gap = gap;
                    best = v;
                }
            }
            if (best < 0) break;
            const Stop& s = inst.stop(best);
            t = std::max(t + inst.travel(prev, best), s.ready) + s.service;
            load += s.demand;
            prev = best;
            route.push_back(best);
            done[idx(best)] = true;
            --left;
        }
        if (route.empty()) break;
        sol.routes.push_back(std::move(route));
    }
    for (int v = 1; v < inst.nodes(); ++v) {
        if (!done[idx(v)]) sol.unassigned.push_back(v);
    }
    return sol;
}

Solution clarke_wright(const Instance& inst) {
    const int n = inst.nodes();
    std::vector<std::vector<int>> routes(idx(n));
    std::vector<int> route_of(idx(n), -1);
    std::vector<int> load(idx(n), 0);
    Solution sol;
    for (int u = 1; u < n; ++u) {
        const int solo[] = {u};
        if (evaluate_route(inst, solo).feasible) {
            routes[idx(u)] = {u};
            route_of[idx(u)] = u;
            load[idx(u)] = inst.stop(u).demand;
        } else {
            sol.unassigned.push_back(u);
        }
    }

    struct Saving {
        Pence value;
        int i;
        int j;
    };
    std::vector<Saving> savings;
    for (int i = 1; i < n; ++i) {
        if (route_of[idx(i)] < 0) continue;
        for (int j = 1; j < n; ++j) {
            if (i == j || route_of[idx(j)] < 0) continue;
            const Pence s = inst.arc(i, 0) + inst.arc(0, j) - inst.arc(i, j);
            if (s > 0) savings.push_back({s, i, j});
        }
    }
    std::sort(savings.begin(), savings.end(), [](const Saving& a, const Saving& b) {
        return std::tie(b.value, a.i, a.j) < std::tie(a.value, b.i, b.j);
    });

    std::vector<int> merged;
    for (const auto& [value, i, j] : savings) {
        const int ri = route_of[idx(i)];
        const int rj = route_of[idx(j)];
        if (ri == rj) continue;
        auto& a = routes[idx(ri)];
        auto& b = routes[idx(rj)];
        if (a.back() != i || b.front() != j) continue;
        if (load[idx(ri)] + load[idx(rj)] > inst.fleet().capacity) continue;
        merged = a;
        merged.insert(merged.end(), b.begin(), b.end());
        if (!evaluate_route(inst, merged).feasible) continue;
        for (const int v : b) route_of[idx(v)] = ri;
        load[idx(ri)] += load[idx(rj)];
        a.swap(merged);
        b.clear();
    }

    for (auto& r : routes) {
        if (!r.empty()) sol.routes.push_back(std::move(r));
    }
    if (static_cast<int>(sol.routes.size()) > inst.fleet().vans) {
        // Keep the busiest routes; break up the rest and let insertion place their customers.
        std::stable_sort(sol.routes.begin(), sol.routes.end(),
                         [](const auto& a, const auto& b) { return a.size() > b.size(); });
        for (std::size_t r = idx(inst.fleet().vans); r < sol.routes.size(); ++r) {
            sol.unassigned.insert(sol.unassigned.end(), sol.routes[r].begin(), sol.routes[r].end());
        }
        sol.routes.resize(idx(inst.fleet().vans));
        greedy_insert(inst, sol);
    }
    normalise(sol);
    return sol;
}

}  // namespace vro
