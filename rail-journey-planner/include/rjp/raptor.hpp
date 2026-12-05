#pragma once

#include <cstddef>
#include <vector>

#include "rjp/journey.hpp"

namespace rjp {

struct RaptorStats {
    int rounds = 0;
    std::size_t routes_scanned = 0;
    std::size_t stops_visited = 0;
};

/// Round-based public transit routing (Delling, Pajor, Werneck 2012). Round k finds the
/// earliest arrival using at most k trains, so the result is the Pareto set over
/// (arrival time, number of trains). Uses local and target pruning. One instance per
/// thread: it keeps scratch buffers between queries.
class Raptor {
  public:
    explicit Raptor(const Network& net);

    /// Pareto-optimal journeys, fewest trains first; each later journey arrives strictly
    /// earlier than the one before it.
    [[nodiscard]] std::vector<Journey> pareto(const Query& q);
    [[nodiscard]] const RaptorStats& last_stats() const noexcept { return stats_; }

  private:
    enum class Via : std::uint8_t { None, Inherited, Train, Walk, Origin };
    struct Label {
        Time arr = kUnreachable;    // by train (or the origin itself)
        Time foot = kUnreachable;   // by a walk after a train / from the origin
        Time ready = kUnreachable;  // earliest time a train may be boarded here
        Via arr_via = Via::None;
        Via foot_via = Via::None;
        TripId trip = 0;
        std::uint32_t board_seq = 0;
        std::uint32_t alight_seq = 0;
        StationId walk_from = 0;
    };

    void start_round(int k);
    void scan_routes(int k);
    void relax_footpaths(int k, const std::vector<StationId>& improved);
    [[nodiscard]] Journey reconstruct(const Query& q, int k, bool via_train) const;

    const Network* net_;
    Query q_{};
    std::vector<std::vector<Label>> rounds_;
    std::vector<Time> best_arr_;
    std::vector<Time> best_foot_;
    std::vector<char> marked_;
    std::vector<StationId> marked_list_;
    std::vector<std::int64_t> route_start_;  // earliest marked index per route, -1 if none
    std::vector<RouteId> routes_to_scan_;
    Time target_bound_ = kUnreachable;
    RaptorStats stats_;
};

}  // namespace rjp
