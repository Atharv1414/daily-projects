#include "rjp/profile.hpp"

#include <algorithm>

#include "rjp/csa.hpp"

namespace rjp {

std::vector<Journey> profile_search(const Network& net, StationId from, StationId to,
                                    Time window_start, Time window_end) {
    // Departure opportunities: trains leaving the origin, or leaving a station we can walk
    // to from the origin (shifted back by the walk).
    std::vector<Time> candidates;
    for (const auto& c : net.connections()) {
        if (c.from == from && c.departure >= window_start && c.departure <= window_end) {
            candidates.push_back(c.departure);
        }
    }
    for (const auto& f : net.footpaths_from(from)) {
        for (const auto& c : net.connections()) {
            const Time leave = c.departure - f.duration;
            if (c.from == f.to && leave >= window_start && leave <= window_end) {
                candidates.push_back(leave);
            }
        }
    }
    std::sort(candidates.begin(), candidates.end(), std::greater<>());
    candidates.erase(std::unique(candidates.begin(), candidates.end()), candidates.end());

    ConnectionScan csa(net);
    std::vector<Journey> out;
    Time best_arrival = kUnreachable;
    for (const Time t : candidates) {
        auto j = csa.earliest_arrival(Query{from, to, t, 8});
        if (!j || j->arrival() >= best_arrival) {
            continue;
        }
        best_arrival = j->arrival();
        j->query_time = t;
        out.push_back(std::move(*j));
    }
    std::reverse(out.begin(), out.end());
    return out;
}

}  // namespace rjp
