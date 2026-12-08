#include "vro/local_search.hpp"

#include <algorithm>
#include <cstdlib>
#include <numeric>

namespace vro {

const char* move_name(Move m) {
    switch (m) {
        case Move::Relocate:
            return "relocate";
        case Move::OrOpt:
            return "or-opt";
        case Move::Swap:
            return "swap";
        case Move::TwoOpt:
            return "2-opt";
        case Move::TwoOptStar:
            return "2-opt*";
    }
    return "?";
}

int LocalSearchStats::total_moves() const {
    return std::accumulate(std::begin(moves), std::end(moves), 0);
}

namespace {

using Route = std::vector<int>;

class Searcher {
  public:
    Searcher(const Instance& inst, Solution& sol, LocalSearchStats& stats)
        : inst_(inst), sol_(sol), stats_(stats) {
        route_of_.assign(idx(inst.nodes()), -1);
        pos_of_.assign(idx(inst.nodes()), -1);
        for (std::size_t r = 0; r < sol_.routes.size(); ++r) reindex(r);
    }

    [[nodiscard]] int route_of(int u) const { return route_of_[idx(u)]; }

    /// Tries every move that puts v next to u. Applies the first improving feasible one.
    bool try_pair(int u, int v) {
        const int a = route_of_[idx(u)];
        const int b = route_of_[idx(v)];
        if (a < 0 || b < 0) return false;
        const int p = pos_of_[idx(u)];
        const int q = pos_of_[idx(v)];
        // Move u's segment to just after v, or just before v.
        for (int len = 1; len <= 3; ++len) {
            if (relocate(a, p, len, b, q)) return true;
            if (relocate(a, p, len, b, q - 1)) return true;
        }
        if (swap(a, p, b, q)) return true;
        if (a == b) return two_opt(a, p, q);
        return two_opt_star(a, p, b, q);
    }

  private:
    [[nodiscard]] int size(int r) const { return static_cast<int>(sol_.routes[idx(r)].size()); }
    [[nodiscard]] int node(int r, int p) const {
        const auto& route = sol_.routes[idx(r)];
        return (p < 0 || p >= static_cast<int>(route.size())) ? 0 : route[idx(p)];
    }
    [[nodiscard]] Pence arc(int i, int j) const { return inst_.arc(i, j); }

    void reindex(std::size_t r) {
        const auto& route = sol_.routes[r];
        for (std::size_t p = 0; p < route.size(); ++p) {
            route_of_[idx(route[p])] = static_cast<int>(r);
            pos_of_[idx(route[p])] = static_cast<int>(p);
        }
    }

    [[nodiscard]] bool feasible(const Route& r) const {
        return r.empty() || evaluate_route(inst_, r).feasible;
    }

    [[nodiscard]] Pence cost(const Route& r) const {
        return r.empty() ? 0 : route_arc_cost(inst_, r) + inst_.fleet().van_day;
    }

    /// Commits candidate routes if they are feasible and strictly cheaper than the originals.
    bool commit(Move kind, int a, Route new_a, int b, Route new_b) {
        const bool two = a != b;
        if (!feasible(new_a) || (two && !feasible(new_b))) return false;
        Pence before = cost(sol_.routes[idx(a)]);
        Pence after = cost(new_a);
        if (two) {
            before += cost(sol_.routes[idx(b)]);
            after += cost(new_b);
        }
        if (after >= before) return false;  // the O(1) estimate is a filter; this is the truth
        sol_.routes[idx(a)] = std::move(new_a);
        reindex(idx(a));
        if (two) {
            sol_.routes[idx(b)] = std::move(new_b);
            reindex(idx(b));
        }
        stats_.moves[static_cast<int>(kind)] += 1;
        stats_.gained += before - after;
        return true;
    }

    static Route slice(const Route& r, int from, int to) {  // [from, to)
        return {r.begin() + from, r.begin() + to};
    }

    /// Moves A[p, p+len) to just after position `after` of route B (after = -1: route start).
    bool relocate(int a, int p, int len, int b, int after) {
        if (p + len > size(a)) return false;
        if (a == b && after >= p - 1 && after <= p + len - 1) return false;
        const int first = node(a, p);
        const int last = node(a, p + len - 1);
        const int prev_a = node(a, p - 1);
        const int next_a = node(a, p + len);
        const int x = node(b, after);
        const int y = node(b, after + 1);
        Pence delta = arc(prev_a, next_a) - arc(prev_a, first) - arc(last, next_a) + arc(x, first) +
                      arc(last, y) - arc(x, y);
        if (a != b && len == size(a)) delta -= inst_.fleet().van_day;
        if (delta >= 0) return false;

        const Route& ra = sol_.routes[idx(a)];
        const Move kind = len == 1 ? Move::Relocate : Move::OrOpt;
        Route seg = slice(ra, p, p + len);
        Route rest = slice(ra, 0, p);
        rest.insert(rest.end(), ra.begin() + p + len, ra.end());
        if (a == b) {
            const int at = after < p ? after + 1 : after - len + 1;
            rest.insert(rest.begin() + at, seg.begin(), seg.end());
            return commit(kind, a, std::move(rest), a, {});
        }
        Route rb = sol_.routes[idx(b)];
        rb.insert(rb.begin() + after + 1, seg.begin(), seg.end());
        return commit(kind, a, std::move(rest), b, std::move(rb));
    }

    bool swap(int a, int p, int b, int q) {
        if (a == b && std::abs(p - q) <= 1) return false;
        const int u = node(a, p);
        const int v = node(b, q);
        const int pa = node(a, p - 1);
        const int na = node(a, p + 1);
        const int pb = node(b, q - 1);
        const int nb = node(b, q + 1);
        const Pence delta = arc(pa, v) + arc(v, na) - arc(pa, u) - arc(u, na) + arc(pb, u) +
                            arc(u, nb) - arc(pb, v) - arc(v, nb);
        if (delta >= 0) return false;
        Route ra = sol_.routes[idx(a)];
        if (a == b) {
            std::swap(ra[idx(p)], ra[idx(q)]);
            return commit(Move::Swap, a, std::move(ra), a, {});
        }
        Route rb = sol_.routes[idx(b)];
        std::swap(ra[idx(p)], rb[idx(q)]);
        return commit(Move::Swap, a, std::move(ra), b, std::move(rb));
    }

    /// Same route: reverse A(p, q] so that u is followed directly by v.
    bool two_opt(int a, int p, int q) {
        if (q <= p + 1) return false;
        const int u = node(a, p);
        const int v = node(a, q);
        const int after_u = node(a, p + 1);
        const int after_v = node(a, q + 1);
        const Pence delta = arc(u, v) + arc(after_u, after_v) - arc(u, after_u) - arc(v, after_v);
        if (delta >= 0) return false;
        Route ra = sol_.routes[idx(a)];
        std::reverse(ra.begin() + p + 1, ra.begin() + q + 1);
        return commit(Move::TwoOpt, a, std::move(ra), a, {});
    }

    /// Different routes: swap tails so that u is followed by v.
    /// A' = A[..p] + B[q..],  B' = B[..q) + A(p..].
    bool two_opt_star(int a, int p, int b, int q) {
        const int u = node(a, p);
        const int v = node(b, q);
        const int after_u = node(a, p + 1);
        const int before_v = node(b, q - 1);
        Pence delta = arc(u, v) + arc(before_v, after_u) - arc(u, after_u) - arc(before_v, v);
        if (q == 0 && p == size(a) - 1) delta -= inst_.fleet().van_day;
        if (delta >= 0) return false;
        const Route& ra = sol_.routes[idx(a)];
        const Route& rb = sol_.routes[idx(b)];
        Route na = slice(ra, 0, p + 1);
        na.insert(na.end(), rb.begin() + q, rb.end());
        Route nb = slice(rb, 0, q);
        nb.insert(nb.end(), ra.begin() + p + 1, ra.end());
        return commit(Move::TwoOptStar, a, std::move(na), b, std::move(nb));
    }

    const Instance& inst_;
    Solution& sol_;
    LocalSearchStats& stats_;
    std::vector<int> route_of_;
    std::vector<int> pos_of_;
};

}  // namespace

LocalSearchStats improve(const Instance& inst, Solution& sol, Rng& rng,
                         const LocalSearchOptions& options) {
    LocalSearchStats stats;
    Searcher search(inst, sol, stats);
    std::vector<int> order;
    for (int u = 1; u < inst.nodes(); ++u) order.push_back(u);
    for (; stats.passes < options.max_passes;) {
        ++stats.passes;
        bool improved = false;
        rng.shuffle(order);
        for (const int u : order) {
            if (search.route_of(u) < 0) continue;
            const auto near = inst.neighbours(u);
            const std::size_t k = std::min(near.size(), idx(std::max(0, options.neighbours)));
            for (std::size_t i = 0; i < k; ++i) {
                if (search.try_pair(u, near[i])) {
                    improved = true;
                    break;
                }
            }
        }
        if (!improved) break;
    }
    normalise(sol);
    return stats;
}

}  // namespace vro
