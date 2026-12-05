#pragma once

#include <cstdint>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "rjp/result.hpp"
#include "rjp/time.hpp"

namespace rjp {

using StationId = std::uint32_t;
using TripId = std::uint32_t;
using RouteId = std::uint32_t;

struct Station {
    std::string code;  ///< CRS-style three-letter code, unique.
    std::string name;
    Time min_change = minutes(5);  ///< Minimum interchange time between two trains here.
};

struct StopTime {
    StationId station = 0;
    Time arrival = 0;
    Time departure = 0;
};

struct Trip {
    std::string id;             ///< Headcode-style id, unique, e.g. "1S07".
    std::string operator_code;  ///< Two-letter operator code, e.g. "EC".
    std::vector<StopTime> stops;
};

/// A walk or short Underground hop between two stations; the duration already includes
/// the time needed to get from one train to the other.
struct Footpath {
    StationId from = 0;
    StationId to = 0;
    Time duration = 0;
};

/// One elementary hop of one train between two consecutive calls.
struct Connection {
    StationId from = 0;
    StationId to = 0;
    Time departure = 0;
    Time arrival = 0;
    TripId trip = 0;
    std::uint32_t seq = 0;  ///< Index of the departure call within the trip.
};

/// Trips that call at exactly the same stations in the same order and never overtake
/// one another (RAPTOR's FIFO requirement). Trips are sorted by departure.
struct Route {
    std::vector<StationId> stations;
    std::vector<TripId> trips;
};

/// Where a station appears on a route.
struct RouteStop {
    RouteId route = 0;
    std::uint32_t index = 0;
};

/// Immutable, validated timetable with the indexes every algorithm needs. Built once and
/// shared read-only between threads.
class Network {
  public:
    /// Validates the input and builds connection, route and footpath indexes. Collects
    /// every problem it finds into a single error message.
    [[nodiscard]] static Result<Network> build(std::vector<Station> stations,
                                               std::vector<Trip> trips,
                                               std::vector<Footpath> footpaths);

    [[nodiscard]] std::size_t station_count() const noexcept { return stations_.size(); }
    [[nodiscard]] const Station& station(StationId id) const { return stations_.at(id); }
    [[nodiscard]] std::span<const Station> stations() const noexcept { return stations_; }
    [[nodiscard]] std::optional<StationId> find_station(std::string_view code) const;

    [[nodiscard]] std::size_t trip_count() const noexcept { return trips_.size(); }
    [[nodiscard]] const Trip& trip(TripId id) const { return trips_.at(id); }
    [[nodiscard]] std::span<const Trip> trips() const noexcept { return trips_; }
    [[nodiscard]] std::optional<TripId> find_trip(std::string_view id) const;

    /// All connections, sorted by departure time (ties by arrival).
    [[nodiscard]] std::span<const Connection> connections() const noexcept { return connections_; }
    /// Index of the first connection departing at or after `t` (binary search).
    [[nodiscard]] std::size_t first_connection_at_or_after(Time t) const noexcept;

    [[nodiscard]] std::span<const Footpath> footpaths() const noexcept { return footpaths_; }
    [[nodiscard]] std::span<const Footpath> footpaths_from(StationId s) const;

    [[nodiscard]] std::span<const Route> routes() const noexcept { return routes_; }
    [[nodiscard]] std::span<const RouteStop> routes_at(StationId s) const;
    [[nodiscard]] RouteId route_of(TripId t) const { return route_of_trip_.at(t); }

  private:
    Network() = default;

    std::vector<Station> stations_;
    std::vector<Trip> trips_;
    std::vector<Footpath> footpaths_;            // sorted by `from`
    std::vector<std::size_t> footpath_offsets_;  // CSR offsets per station
    std::vector<Connection> connections_;
    std::vector<Route> routes_;
    std::vector<RouteId> route_of_trip_;
    std::vector<RouteStop> route_stops_;  // CSR, grouped by station
    std::vector<std::size_t> route_stop_offsets_;
    std::unordered_map<std::string, StationId> station_by_code_;
    std::unordered_map<std::string, TripId> trip_by_id_;
};

}  // namespace rjp
