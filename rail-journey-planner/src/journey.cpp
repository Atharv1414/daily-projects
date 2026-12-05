#include "rjp/journey.hpp"

#include <algorithm>
#include <sstream>

namespace rjp {

int Journey::trains() const noexcept {
    return static_cast<int>(std::count_if(legs.begin(), legs.end(),
                                          [](const Leg& l) { return l.kind == Leg::Kind::Train; }));
}

std::optional<Time> tightest_slack(const Network& net, const Journey& j) {
    std::optional<Time> best;
    for (std::size_t i = 1; i < j.legs.size(); ++i) {
        const auto& prev = j.legs[i - 1];
        const auto& cur = j.legs[i];
        if (prev.kind == Leg::Kind::Train && cur.kind == Leg::Kind::Train) {
            const Time slack = cur.departure - prev.arrival - net.station(cur.from).min_change;
            best = best ? std::min(*best, slack) : slack;
        }
    }
    return best;
}

std::string check_journey(const Network& net, const Query& q, const Journey& j) {
    if (j.legs.empty()) {
        return q.from == q.to ? "" : "empty journey between different stations";
    }
    if (j.legs.front().from != q.from) {
        return "journey does not start at the origin";
    }
    if (j.legs.back().to != q.to) {
        return "journey does not end at the destination";
    }
    if (j.legs.front().departure < q.depart) {
        return "journey leaves before the requested time";
    }
    for (std::size_t i = 0; i < j.legs.size(); ++i) {
        const auto& leg = j.legs[i];
        if (leg.kind == Leg::Kind::Train) {
            if (!leg.trip || *leg.trip >= net.trip_count()) {
                return "train leg without a valid trip";
            }
            const auto& stops = net.trip(*leg.trip).stops;
            if (leg.board_seq >= leg.alight_seq || leg.alight_seq >= stops.size()) {
                return "train leg with bad call indexes";
            }
            const auto& b = stops[leg.board_seq];
            const auto& a = stops[leg.alight_seq];
            if (b.station != leg.from || a.station != leg.to || b.departure != leg.departure ||
                a.arrival != leg.arrival) {
                return "train leg does not match the timetable";
            }
        } else {
            bool found = false;
            for (const auto& f : net.footpaths_from(leg.from)) {
                if (f.to == leg.to && leg.arrival - leg.departure == f.duration) {
                    found = true;
                }
            }
            if (!found) {
                return "walk leg does not match a footpath";
            }
        }
        if (i > 0) {
            const auto& prev = j.legs[i - 1];
            if (prev.to != leg.from) {
                return "legs are not contiguous";
            }
            if (prev.kind == Leg::Kind::Walk && leg.kind == Leg::Kind::Walk) {
                return "two walks in a row";
            }
            const Time needed = (prev.kind == Leg::Kind::Train && leg.kind == Leg::Kind::Train)
                                    ? net.station(leg.from).min_change
                                    : 0;
            if (leg.departure < prev.arrival + needed) {
                return "connection at " + net.station(leg.from).code + " is shorter than allowed";
            }
        }
    }
    return "";
}

std::string format_journey(const Network& net, const Journey& j) {
    std::ostringstream out;
    if (j.legs.empty()) {
        out << "  (already there)\n";
        return out.str();
    }
    for (std::size_t i = 0; i < j.legs.size(); ++i) {
        const auto& leg = j.legs[i];
        const auto& from = net.station(leg.from);
        const auto& to = net.station(leg.to);
        const bool continues_on_foot =
            i > 0 && j.legs[i - 1].arrival == leg.departure && leg.kind == Leg::Kind::Walk;
        if (!continues_on_foot) {
            out << "  " << format_time(leg.departure) << "  dep " << from.name << " (" << from.code
                << ")\n";
        }
        if (leg.kind == Leg::Kind::Train) {
            const auto& trip = net.trip(*leg.trip);
            out << "         " << trip.operator_code << " " << trip.id << ", "
                << (leg.alight_seq - leg.board_seq) << " stop(s), "
                << format_duration(leg.arrival - leg.departure) << "\n";
        } else {
            out << "         walk / Underground transfer, "
                << format_duration(leg.arrival - leg.departure) << "\n";
        }
        out << "  " << format_time(leg.arrival) << "  arr " << to.name << " (" << to.code << ")\n";
    }
    out << "  = " << format_duration(j.arrival() - j.departure()) << ", " << j.changes()
        << " change(s)";
    if (const auto slack = tightest_slack(net, j)) {
        out << ", tightest connection has " << format_duration(*slack) << " spare";
    }
    out << "\n";
    return out.str();
}

}  // namespace rjp
