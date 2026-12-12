#include "rte/best_path.hpp"

#include <map>
#include <vector>

namespace rte {

std::string_view to_string(Origin origin) noexcept {
    switch (origin) {
        case Origin::Igp:
            return "i";
        case Origin::Egp:
            return "e";
        case Origin::Incomplete:
            return "?";
    }
    return "?";
}

std::string_view to_string(Relationship relationship) noexcept {
    switch (relationship) {
        case Relationship::Customer:
            return "customer";
        case Relationship::Peering:
            return "peer";
        case Relationship::Transit:
            return "transit";
        case Relationship::Internal:
            return "internal";
    }
    return "unknown";
}

std::string_view to_string(DecisionStep step) noexcept {
    switch (step) {
        case DecisionStep::LocalPref:
            return "local-pref";
        case DecisionStep::AsPathLength:
            return "as-path-length";
        case DecisionStep::OriginCode:
            return "origin";
        case DecisionStep::Med:
            return "med";
        case DecisionStep::EbgpOverIbgp:
            return "ebgp-over-ibgp";
        case DecisionStep::IgpCost:
            return "igp-cost";
        case DecisionStep::RouterId:
            return "router-id";
        case DecisionStep::LowestPeer:
            return "peer-id";
        case DecisionStep::Identical:
            return "only-candidate";
    }
    return "unknown";
}

namespace {

/// Returns < 0 when a is better, given that larger values are better.
template <typename T>
int prefer_higher(T a, T b) noexcept {
    return a > b ? -1 : (a < b ? 1 : 0);
}

template <typename T>
int prefer_lower(T a, T b) noexcept {
    return a < b ? -1 : (a > b ? 1 : 0);
}

}  // namespace

Comparison compare_routes(const Route& a, const Route& b, bool compare_med) noexcept {
    if (const int c = prefer_higher(a.attrs.local_pref, b.attrs.local_pref); c != 0) {
        return {c, DecisionStep::LocalPref};
    }
    if (const int c = prefer_lower(a.attrs.as_path.size(), b.attrs.as_path.size()); c != 0) {
        return {c, DecisionStep::AsPathLength};
    }
    if (const int c =
            prefer_lower(static_cast<int>(a.attrs.origin), static_cast<int>(b.attrs.origin));
        c != 0) {
        return {c, DecisionStep::OriginCode};
    }
    if (compare_med) {
        if (const int c = prefer_lower(a.attrs.med, b.attrs.med); c != 0) {
            return {c, DecisionStep::Med};
        }
    }
    const auto ebgp_rank = [](const Route& r) { return r.peer_type == PeerType::Ebgp ? 0 : 1; };
    if (const int c = prefer_lower(ebgp_rank(a), ebgp_rank(b)); c != 0) {
        return {c, DecisionStep::EbgpOverIbgp};
    }
    if (const int c = prefer_lower(a.igp_cost, b.igp_cost); c != 0) {
        return {c, DecisionStep::IgpCost};
    }
    if (const int c = prefer_lower(a.router_id, b.router_id); c != 0) {
        return {c, DecisionStep::RouterId};
    }
    if (const int c = prefer_lower(a.peer, b.peer); c != 0) {
        return {c, DecisionStep::LowestPeer};
    }
    return {0, DecisionStep::Identical};
}

std::optional<Selection> select_best(std::span<const Route> candidates) {
    // Best index per neighbour AS (ordered map: deterministic iteration).
    std::map<Asn, std::size_t> group_best;
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        if (candidates[i].suppressed) {
            continue;
        }
        const Asn as = candidates[i].neighbour_as();
        auto [it, inserted] = group_best.try_emplace(as, i);
        if (!inserted && compare_routes(candidates[i], candidates[it->second], true).order < 0) {
            it->second = i;
        }
    }
    if (group_best.empty()) {
        return std::nullopt;
    }
    std::optional<std::size_t> best;
    for (const auto& [as, index] : group_best) {
        if (!best || compare_routes(candidates[index], candidates[*best], false).order < 0) {
            best = index;
        }
    }
    // Explain the win: the closest rival is the one separated at the latest
    // decision step, and that step is what decided the route.
    bool any_rival = false;
    auto deciding = DecisionStep::LocalPref;
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        if (i == *best || candidates[i].suppressed) {
            continue;
        }
        const bool same_as = candidates[i].neighbour_as() == candidates[*best].neighbour_as();
        const auto step = compare_routes(candidates[*best], candidates[i], same_as).step;
        if (!any_rival || step > deciding) {
            deciding = step;
        }
        any_rival = true;
    }
    return Selection{*best, any_rival ? deciding : DecisionStep::Identical};
}

std::optional<std::size_t> select_best_naive(std::span<const Route> candidates) {
    std::optional<std::size_t> best;
    for (std::size_t i = 0; i < candidates.size(); ++i) {
        if (candidates[i].suppressed) {
            continue;
        }
        if (!best) {
            best = i;
            continue;
        }
        const bool same_as = candidates[i].neighbour_as() == candidates[*best].neighbour_as();
        if (compare_routes(candidates[i], candidates[*best], same_as).order < 0) {
            best = i;
        }
    }
    return best;
}

}  // namespace rte
