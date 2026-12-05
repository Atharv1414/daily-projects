#include "rjp/network.hpp"

#include <algorithm>
#include <map>
#include <sstream>

namespace rjp {
namespace {

constexpr std::size_t kMaxReportedErrors = 20;

class ErrorList {
  public:
    void add(std::string message) {
        ++count_;
        if (messages_.size() < kMaxReportedErrors) {
            messages_.push_back(std::move(message));
        }
    }
    [[nodiscard]] bool empty() const noexcept { return count_ == 0; }
    [[nodiscard]] Error to_error() const {
        std::ostringstream out;
        out << count_ << " timetable error(s)";
        for (const auto& m : messages_) {
            out << "\n  - " << m;
        }
        if (count_ > messages_.size()) {
            out << "\n  ... and " << (count_ - messages_.size()) << " more";
        }
        return Error{out.str()};
    }

  private:
    std::vector<std::string> messages_;
    std::size_t count_ = 0;
};

void validate_trip(const Trip& trip, std::size_t station_count, ErrorList& errors) {
    if (trip.stops.size() < 2) {
        errors.add("trip " + trip.id + " has fewer than two calls");
        return;
    }
    for (std::size_t i = 0; i < trip.stops.size(); ++i) {
        const auto& st = trip.stops[i];
        if (st.station >= station_count) {
            errors.add("trip " + trip.id + " calls at unknown station index " +
                       std::to_string(st.station));
            return;
        }
        if (st.departure < st.arrival) {
            errors.add("trip " + trip.id + " departs call " + std::to_string(i) +
                       " before it arrives");
        }
        if (i > 0) {
            const auto& prev = trip.stops[i - 1];
            if (st.arrival <= prev.departure) {
                errors.add("trip " + trip.id + " has non-increasing times at call " +
                           std::to_string(i));
            }
            if (st.station == prev.station) {
                errors.add("trip " + trip.id + " calls at the same station twice in a row");
            }
        }
    }
}

/// True when `later` never overtakes `earlier` at any call (both have the same pattern).
bool keeps_order(const Trip& earlier, const Trip& later) {
    for (std::size_t i = 0; i < earlier.stops.size(); ++i) {
        if (later.stops[i].departure < earlier.stops[i].departure ||
            later.stops[i].arrival < earlier.stops[i].arrival) {
            return false;
        }
    }
    return true;
}

}  // namespace

Result<Network> Network::build(std::vector<Station> stations, std::vector<Trip> trips,
                               std::vector<Footpath> footpaths) {
    ErrorList errors;
    Network net;

    for (std::size_t i = 0; i < stations.size(); ++i) {
        const auto& s = stations[i];
        if (s.code.empty()) {
            errors.add("station " + std::to_string(i) + " has an empty code");
        }
        if (s.min_change < 0) {
            errors.add("station " + s.code + " has a negative minimum change time");
        }
        if (!net.station_by_code_.emplace(s.code, static_cast<StationId>(i)).second) {
            errors.add("duplicate station code " + s.code);
        }
    }
    for (std::size_t i = 0; i < trips.size(); ++i) {
        validate_trip(trips[i], stations.size(), errors);
        if (!net.trip_by_id_.emplace(trips[i].id, static_cast<TripId>(i)).second) {
            errors.add("duplicate trip id " + trips[i].id);
        }
    }
    for (const auto& f : footpaths) {
        if (f.from >= stations.size() || f.to >= stations.size() || f.from == f.to) {
            errors.add("footpath with invalid endpoints");
        } else if (f.duration <= 0) {
            errors.add("footpath " + stations[f.from].code + "->" + stations[f.to].code +
                       " must take positive time");
        }
    }
    if (!errors.empty()) {
        return errors.to_error();
    }

    net.stations_ = std::move(stations);
    net.trips_ = std::move(trips);

    // Footpaths in CSR form, keeping only the fastest one per ordered pair.
    std::sort(footpaths.begin(), footpaths.end(), [](const Footpath& a, const Footpath& b) {
        return std::tie(a.from, a.to, a.duration) < std::tie(b.from, b.to, b.duration);
    });
    footpaths.erase(std::unique(footpaths.begin(), footpaths.end(),
                                [](const Footpath& a, const Footpath& b) {
                                    return a.from == b.from && a.to == b.to;
                                }),
                    footpaths.end());
    net.footpaths_ = std::move(footpaths);
    net.footpath_offsets_.assign(net.stations_.size() + 1, 0);
    for (const auto& f : net.footpaths_) {
        ++net.footpath_offsets_[f.from + 1];
    }
    for (std::size_t i = 1; i < net.footpath_offsets_.size(); ++i) {
        net.footpath_offsets_[i] += net.footpath_offsets_[i - 1];
    }

    // Connections sorted by departure.
    for (std::size_t t = 0; t < net.trips_.size(); ++t) {
        const auto& stops = net.trips_[t].stops;
        for (std::size_t i = 0; i + 1 < stops.size(); ++i) {
            net.connections_.push_back(Connection{
                stops[i].station, stops[i + 1].station, stops[i].departure, stops[i + 1].arrival,
                static_cast<TripId>(t), static_cast<std::uint32_t>(i)});
        }
    }
    std::sort(net.connections_.begin(), net.connections_.end(),
              [](const Connection& a, const Connection& b) {
                  return std::tie(a.departure, a.arrival, a.trip) <
                         std::tie(b.departure, b.arrival, b.trip);
              });

    // Routes: group by stopping pattern, then split so that no trip overtakes another.
    std::map<std::vector<StationId>, std::vector<TripId>> by_pattern;
    for (std::size_t t = 0; t < net.trips_.size(); ++t) {
        std::vector<StationId> pattern;
        pattern.reserve(net.trips_[t].stops.size());
        for (const auto& st : net.trips_[t].stops) {
            pattern.push_back(st.station);
        }
        by_pattern[pattern].push_back(static_cast<TripId>(t));
    }
    net.route_of_trip_.assign(net.trips_.size(), 0);
    for (auto& [pattern, trip_ids] : by_pattern) {
        std::sort(trip_ids.begin(), trip_ids.end(), [&](TripId a, TripId b) {
            return net.trips_[a].stops.front().departure < net.trips_[b].stops.front().departure;
        });
        const std::size_t first_route = net.routes_.size();
        for (const TripId t : trip_ids) {
            bool placed = false;
            for (std::size_t r = first_route; r < net.routes_.size() && !placed; ++r) {
                auto& route = net.routes_[r];
                if (keeps_order(net.trips_[route.trips.back()], net.trips_[t])) {
                    route.trips.push_back(t);
                    net.route_of_trip_[t] = static_cast<RouteId>(r);
                    placed = true;
                }
            }
            if (!placed) {
                net.routes_.push_back(Route{pattern, {t}});
                net.route_of_trip_[t] = static_cast<RouteId>(net.routes_.size() - 1);
            }
        }
    }

    // Station -> (route, index) in CSR form.
    net.route_stop_offsets_.assign(net.stations_.size() + 1, 0);
    for (const auto& route : net.routes_) {
        for (const StationId s : route.stations) {
            ++net.route_stop_offsets_[s + 1];
        }
    }
    for (std::size_t i = 1; i < net.route_stop_offsets_.size(); ++i) {
        net.route_stop_offsets_[i] += net.route_stop_offsets_[i - 1];
    }
    net.route_stops_.resize(net.route_stop_offsets_.back());
    std::vector<std::size_t> cursor(net.route_stop_offsets_.begin(),
                                    net.route_stop_offsets_.end() - 1);
    for (std::size_t r = 0; r < net.routes_.size(); ++r) {
        const auto& stations_on_route = net.routes_[r].stations;
        for (std::size_t i = 0; i < stations_on_route.size(); ++i) {
            net.route_stops_[cursor[stations_on_route[i]]++] =
                RouteStop{static_cast<RouteId>(r), static_cast<std::uint32_t>(i)};
        }
    }
    return net;
}

std::optional<StationId> Network::find_station(std::string_view code) const {
    const auto it = station_by_code_.find(std::string(code));
    if (it == station_by_code_.end()) {
        return std::nullopt;
    }
    return it->second;
}

std::optional<TripId> Network::find_trip(std::string_view id) const {
    const auto it = trip_by_id_.find(std::string(id));
    if (it == trip_by_id_.end()) {
        return std::nullopt;
    }
    return it->second;
}

std::size_t Network::first_connection_at_or_after(Time t) const noexcept {
    const auto it =
        std::lower_bound(connections_.begin(), connections_.end(), t,
                         [](const Connection& c, Time value) { return c.departure < value; });
    return static_cast<std::size_t>(it - connections_.begin());
}

std::span<const Footpath> Network::footpaths_from(StationId s) const {
    const auto begin = footpath_offsets_.at(s);
    const auto end = footpath_offsets_.at(s + 1);
    return std::span<const Footpath>(footpaths_).subspan(begin, end - begin);
}

std::span<const RouteStop> Network::routes_at(StationId s) const {
    const auto begin = route_stop_offsets_.at(s);
    const auto end = route_stop_offsets_.at(s + 1);
    return std::span<const RouteStop>(route_stops_).subspan(begin, end - begin);
}

}  // namespace rjp
