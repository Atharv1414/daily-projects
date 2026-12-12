#pragma once

#include <cstddef>
#include <optional>
#include <span>
#include <string_view>

#include "rte/route.hpp"

namespace rte {

/// The BGP decision process steps (RFC 4271 section 9.1.2.2), in order.
enum class DecisionStep : std::uint8_t {
    LocalPref,
    AsPathLength,
    OriginCode,
    Med,
    EbgpOverIbgp,
    IgpCost,
    RouterId,
    LowestPeer,
    Identical,
};

std::string_view to_string(DecisionStep step) noexcept;

struct Comparison {
    int order = 0;  ///< < 0 when the first route is better, > 0 when the second is
    DecisionStep step = DecisionStep::Identical;
};

/// Compares two usable routes for the same prefix. MED is only compared when
/// `compare_med` is true (callers pass true only for the same neighbour AS).
[[nodiscard]] Comparison compare_routes(const Route& a, const Route& b, bool compare_med) noexcept;

/// How the winner was chosen, for `show route`-style explanations and stats.
struct Selection {
    std::size_t index = 0;  ///< into the candidate span
    DecisionStep decided_by = DecisionStep::Identical;
};

/// Picks the best non-suppressed candidate using "deterministic MED": routes
/// are grouped by neighbour AS, the best of each group is found with MED, and
/// the group winners are compared without MED. Plain pairwise selection is not
/// transitive once MED is involved, so its answer depends on arrival order;
/// this procedure gives the same answer for every order.
[[nodiscard]] std::optional<Selection> select_best(std::span<const Route> candidates);

/// Pairwise left-to-right selection (what a naive implementation does). Kept
/// for the tests that show it is order-dependent.
[[nodiscard]] std::optional<std::size_t> select_best_naive(std::span<const Route> candidates);

}  // namespace rte
