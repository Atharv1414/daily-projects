#pragma once

// The problem: one depot, a fleet of identical vans and a list of delivery stops, each with a
// parcel count, a time window and a service time. Node 0 is the depot; customers are 1..n.

#include <span>
#include <string>
#include <vector>

#include "vro/core.hpp"

namespace vro {

struct Location {
    double lat = 0.0;
    double lon = 0.0;
};

struct Stop {
    std::string id;
    std::string town;
    Location loc;
    int demand = 0;       ///< parcels
    Seconds ready = 0;    ///< earliest service start
    Seconds due = 0;      ///< latest service start
    Seconds service = 0;  ///< time on the doorstep
};

struct Fleet {
    int vans = 16;
    int capacity = 180;  ///< parcels per van
    Seconds shift_start = hours(8);
    Seconds shift_end = hours(18);
    Pence van_day = 6500;          ///< lease, insurance and overheads per van per day
    Pence per_km = 32;             ///< fuel, tyres and maintenance
    Pence driver_per_hour = 1450;  ///< paid for driving and doorstep time
};

/// How straight-line distance turns into road distance and driving time.
struct TravelModel {
    double circuity = 1.3;    ///< road km per straight-line km
    double urban_kmh = 24.0;  ///< speed for the first urban_km of a leg
    double rural_kmh = 56.0;  ///< speed for the rest of the leg
    double urban_km = 4.0;
    Seconds parking = 90;  ///< finding a place to stop, added on arrival at a customer
};

[[nodiscard]] double haversine_km(Location a, Location b);

class Instance {
  public:
    /// Validates the stops and fleet (reporting every problem at once) and builds the distance,
    /// time and cost matrices plus k-nearest neighbour lists for granular search.
    static Result<Instance> create(Stop depot, std::vector<Stop> customers, Fleet fleet,
                                   TravelModel model = {}, int neighbour_count = 25);

    /// For tests and external routing engines: explicit matrices of (n+1)^2 entries, row-major.
    static Result<Instance> from_matrices(Stop depot, std::vector<Stop> customers, Fleet fleet,
                                          std::vector<std::int64_t> metres,
                                          std::vector<Seconds> travel, int neighbour_count = 25);

    [[nodiscard]] int nodes() const { return static_cast<int>(stops_.size()); }
    [[nodiscard]] int customers() const { return nodes() - 1; }
    [[nodiscard]] const Stop& stop(int node) const { return stops_[idx(node)]; }
    [[nodiscard]] const Fleet& fleet() const { return fleet_; }

    [[nodiscard]] std::int64_t metres(int i, int j) const { return metres_[cell(i, j)]; }
    [[nodiscard]] Seconds travel(int i, int j) const { return travel_[cell(i, j)]; }
    /// Running cost of driving i -> j: distance cost plus the driver's time.
    [[nodiscard]] Pence arc(int i, int j) const { return arc_[cell(i, j)]; }
    [[nodiscard]] std::span<const int> neighbours(int node) const;

    [[nodiscard]] int total_demand() const;
    /// Lower bound on vans: total parcels over van capacity, rounded up.
    [[nodiscard]] int min_vans_by_capacity() const;
    /// The doorstep-time cost of a customer: constant whatever the route, but part of the bill.
    [[nodiscard]] Pence service_cost(int node) const;

  private:
    Instance() = default;
    static Result<Instance> build(Stop depot, std::vector<Stop> customers, Fleet fleet,
                                  std::vector<std::int64_t> metres, std::vector<Seconds> travel,
                                  int neighbour_count);
    [[nodiscard]] std::size_t cell(int i, int j) const { return idx(i) * stops_.size() + idx(j); }

    std::vector<Stop> stops_;
    Fleet fleet_;
    std::vector<std::int64_t> metres_;
    std::vector<Seconds> travel_;
    std::vector<Pence> arc_;
    std::vector<int> neighbours_;  ///< k per node, flattened
    int k_ = 0;
};

}  // namespace vro
