#pragma once

#include <cstddef>
#include <optional>
#include <vector>

#include "rjp/journey.hpp"

namespace rjp {

struct ScanStats {
    std::size_t connections_scanned = 0;
    std::size_t labels_improved = 0;
};

/// Connection Scan Algorithm (Dibbelt et al.): one pass over the time-sorted connection
/// array, earliest arrival with unlimited changes. Holds reusable scratch buffers, so one
/// instance must not be shared between threads; create one per worker.
class ConnectionScan {
  public:
    explicit ConnectionScan(const Network& net);

    [[nodiscard]] std::optional<Journey> earliest_arrival(const Query& q);
    [[nodiscard]] const ScanStats& last_stats() const noexcept { return stats_; }

  private:
    struct TrainParent {
        TripId trip = 0;
        std::uint32_t board_seq = 0;
        std::uint32_t alight_seq = 0;
    };

    void reset();
    void reach_by_train(StationId s, Time t, TrainParent parent, Time& target_bound,
                        StationId target);
    [[nodiscard]] Time ready(StationId s) const noexcept;
    [[nodiscard]] Journey reconstruct(const Query& q) const;

    const Network* net_;
    StationId origin_ = 0;
    std::vector<Time> arr_;   // reached by train (or origin at query time)
    std::vector<Time> foot_;  // reached by a walk after a train / from the origin
    std::vector<TrainParent> arr_parent_;
    std::vector<StationId> foot_parent_;
    std::vector<std::int32_t> boarded_at_;  // per trip: call index boarded, or -1
    std::vector<TripId> touched_trips_;
    ScanStats stats_;
};

}  // namespace rjp
