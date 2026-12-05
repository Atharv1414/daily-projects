#include "rjp/disruption.hpp"

#include <algorithm>
#include <charconv>
#include <unordered_set>

namespace rjp {
namespace {

std::vector<std::string> split(const std::string& text, char sep) {
    std::vector<std::string> parts;
    std::string cur;
    for (const char c : text) {
        if (c == sep) {
            parts.push_back(cur);
            cur.clear();
        } else {
            cur += c;
        }
    }
    parts.push_back(cur);
    return parts;
}

std::optional<int> to_int(const std::string& s) {
    int v = 0;
    const auto* end = s.data() + s.size();
    auto [ptr, ec] = std::from_chars(s.data(), end, v);
    if (s.empty() || ec != std::errc{} || ptr != end) {
        return std::nullopt;
    }
    return v;
}

}  // namespace

Result<Disruption> parse_disruption(const std::string& text) {
    const auto parts = split(text, ':');
    if (parts[0] == "cancel" && parts.size() == 2 && !parts[1].empty()) {
        return Disruption{CancelTrip{parts[1]}};
    }
    if (parts[0] == "close" && parts.size() == 2 && !parts[1].empty()) {
        return Disruption{CloseStation{parts[1]}};
    }
    if (parts[0] == "delay" && (parts.size() == 4 || parts.size() == 5)) {
        const auto mins = to_int(parts[3]);
        const auto rec = parts.size() == 5 ? to_int(parts[4]) : std::optional<int>{0};
        if (mins && rec && *mins > 0 && *rec >= 0) {
            return Disruption{DelayTrip{parts[1], parts[2], minutes(*mins), minutes(*rec)}};
        }
    }
    return Error{"cannot parse disruption '" + text +
                 "' (expected cancel:TRIP, delay:TRIP:STATION:MIN[:RECOVERY] or close:CODE)"};
}

Result<Network> apply_disruptions(const Network& base, std::span<const Disruption> disruptions,
                                  DisruptionReport* report) {
    DisruptionReport local;
    std::vector<Station> stations(base.stations().begin(), base.stations().end());
    std::vector<Trip> trips(base.trips().begin(), base.trips().end());
    std::vector<char> cancelled(trips.size(), 0);
    std::unordered_set<StationId> closed;

    for (const auto& d : disruptions) {
        if (const auto* c = std::get_if<CancelTrip>(&d)) {
            const auto t = base.find_trip(c->trip_id);
            if (!t) {
                return Error{"cannot cancel unknown trip " + c->trip_id};
            }
            if (!cancelled[*t]) {
                cancelled[*t] = 1;
                ++local.trips_cancelled;
            }
        } else if (const auto* dl = std::get_if<DelayTrip>(&d)) {
            const auto t = base.find_trip(dl->trip_id);
            const auto s = base.find_station(dl->from_station);
            if (!t || !s) {
                return Error{"cannot delay " + dl->trip_id + " at " + dl->from_station +
                             ": unknown trip or station"};
            }
            auto& stops = trips[*t].stops;
            const auto it = std::find_if(stops.begin(), stops.end(),
                                         [&](const StopTime& st) { return st.station == *s; });
            if (it == stops.end()) {
                return Error{"trip " + dl->trip_id + " does not call at " + dl->from_station};
            }
            // The delay applies to departure from the named call and everything after.
            // Recovery comes out of dwell time, so a train never leaves before it arrives.
            Time remaining = dl->delay;
            it->departure += remaining;
            for (auto next = it + 1; next != stops.end() && remaining > 0; ++next) {
                next->arrival += remaining;
                remaining = std::max<Time>(0, remaining - dl->recovery_per_call);
                next->departure = std::max(next->departure + remaining, next->arrival);
            }
            ++local.trips_delayed;
        } else if (const auto* cs = std::get_if<CloseStation>(&d)) {
            const auto s = base.find_station(cs->station_code);
            if (!s) {
                return Error{"cannot close unknown station " + cs->station_code};
            }
            closed.insert(*s);
        }
    }

    std::vector<Trip> kept;
    kept.reserve(trips.size());
    for (std::size_t i = 0; i < trips.size(); ++i) {
        if (cancelled[i]) {
            continue;
        }
        auto& stops = trips[i].stops;
        const auto before = stops.size();
        std::erase_if(stops, [&](const StopTime& st) { return closed.contains(st.station); });
        local.calls_removed += before - stops.size();
        if (stops.size() < 2) {
            ++local.trips_dropped_too_short;
            continue;
        }
        kept.push_back(std::move(trips[i]));
    }
    std::vector<Footpath> paths;
    for (const auto& f : base.footpaths()) {
        if (!closed.contains(f.from) && !closed.contains(f.to)) {
            paths.push_back(f);
        }
    }
    if (report != nullptr) {
        *report = local;
    }
    return Network::build(std::move(stations), std::move(kept), std::move(paths));
}

}  // namespace rjp
