// The load planner: extreme-point placement with stacking, support and multi-drop rules,
// wrapped in a deterministic multi-start search that runs restarts across threads.
#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include "tlp/core.hpp"
#include "tlp/model.hpp"

namespace tlp {

/// How a candidate position is ranked. Each restart uses one rule; the search keeps the best.
enum class PlacementRule : std::uint8_t {
    kNoseThenFloor,  // fill from the headboard, stacking as soon as possible
    kFloorThenNose,  // fill the floor first, stack last
    kNoseThenSide,   // fill from the headboard, left wall before stacking
};
[[nodiscard]] std::string_view to_string(PlacementRule rule) noexcept;

struct PackOptions {
    std::size_t restarts{48};
    std::size_t threads{0};        // 0 = hardware concurrency
    std::uint64_t seed{20261219};  // restarts are seeded from this, so results are reproducible
    double min_support{0.75};      // share of an item's base that must rest on something
    bool optimise_shift{true};     // slide the load rearwards to balance the axles
};

struct Placement {
    std::size_t item{0};  // index into the item list
    Box box;
    Orientation orientation{Orientation::kLWH};
};

struct Unplaced {
    std::size_t item{0};
    std::string reason;
};

struct Plan {
    std::vector<Placement> placements;  // in loading order
    std::vector<Unplaced> unplaced;
    Mm shift{0};  // gap left at the headboard after balancing (needs restraint if > 0)
    AxleLoads axles;
    bool axles_ok{false};
    double axle_utilisation{0.0};  // worst axle load / limit
    Mm placed_volume{0};
    double placed_weight_kg{0.0};
    double volume_utilisation{0.0};
    double floor_utilisation{0.0};  // share of the floor covered by items standing on it
    PlacementRule rule{PlacementRule::kNoseThenFloor};
    std::size_t restart{0};
};

/// Ordering used by restart 0: furthest drop first (it goes deepest), then heavy and wide
/// items before light, fragile ones so that weight sits low.
[[nodiscard]] std::vector<std::size_t> base_order(const std::vector<Item>& items);

/// One greedy pass over the items in the given order.
[[nodiscard]] Plan pack_once(const std::vector<Item>& items, const TrailerSpec& trailer,
                             std::span<const std::size_t> order, PlacementRule rule,
                             const PackOptions& options);

/// Strict weak ordering: true when a is a better plan than b.
[[nodiscard]] bool better(const Plan& a, const Plan& b) noexcept;

struct SearchStats {
    std::size_t restarts{0};
    std::size_t threads{0};
    std::chrono::microseconds elapsed{0};
};

/// Runs options.restarts greedy passes (perturbed orders, rotating rules) on a pool of
/// std::jthreads. The winner depends only on the seed, never on the thread count.
[[nodiscard]] Plan plan_load(const std::vector<Item>& items, const TrailerSpec& trailer,
                             const PackOptions& options, SearchStats* stats = nullptr);

}  // namespace tlp
