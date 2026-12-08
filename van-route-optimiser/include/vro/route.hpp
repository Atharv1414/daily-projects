#pragma once

// One van's day: leave the depot, visit customers in order, come back before the shift ends.
// A van may wait if it arrives before a window opens; it may never start after a window closes.

#include <span>
#include <vector>

#include "vro/instance.hpp"

namespace vro {

struct RouteStats {
    bool feasible = true;
    int load = 0;
    std::int64_t metres = 0;
    Pence arc_cost = 0;  ///< distance + driving time
    Seconds depart = 0;  ///< latest departure that still meets the first window
    Seconds back = 0;    ///< arrival back at the depot
    Seconds driving = 0;
    Seconds waiting = 0;
    Seconds service = 0;
    Seconds lateness = 0;  ///< total seconds past closed windows (diagnostics only)
    bool over_capacity = false;
    bool after_shift = false;
};

/// Simulates the route from scratch. The independent check every faster method is tested against.
[[nodiscard]] RouteStats evaluate_route(const Instance& inst, std::span<const int> customers);

/// Arc cost only (no feasibility): the sum of the running cost of every leg, depot to depot.
[[nodiscard]] Pence route_arc_cost(const Instance& inst, std::span<const int> customers);

/// Cached timing of one route that answers "can customer u go between positions p-1 and p?" in
/// O(1). `latest[k]` is the latest service start at path position k that keeps every later stop,
/// and the return to the depot, on time (Savelsbergh's forward time slack, computed backwards).
class Schedule {
  public:
    Schedule() = default;
    Schedule(const Instance& inst, std::span<const int> customers) { rebuild(inst, customers); }

    void rebuild(const Instance& inst, std::span<const int> customers);

    /// pos in [0, size]: the new stop goes before the customer currently at `pos`.
    [[nodiscard]] bool can_insert(const Instance& inst, int u, std::size_t pos) const;
    /// Change in arc cost of inserting u at pos.
    [[nodiscard]] Pence insertion_delta(const Instance& inst, int u, std::size_t pos) const;

    [[nodiscard]] int load() const { return load_; }
    [[nodiscard]] std::size_t size() const { return path_.size() - 2; }
    [[nodiscard]] bool feasible() const { return feasible_; }

  private:
    std::vector<int> path_{0, 0};  ///< depot, customers..., depot
    std::vector<Seconds> start_;
    std::vector<Seconds> latest_;
    int load_ = 0;
    bool feasible_ = true;
};

}  // namespace vro
