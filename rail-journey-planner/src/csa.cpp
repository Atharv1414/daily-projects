#include "rjp/csa.hpp"

#include <algorithm>

namespace rjp {

ConnectionScan::ConnectionScan(const Network& net)
    : net_(&net),
      arr_(net.station_count(), kUnreachable),
      foot_(net.station_count(), kUnreachable),
      arr_parent_(net.station_count()),
      foot_parent_(net.station_count(), 0),
      boarded_at_(net.trip_count(), -1) {}

void ConnectionScan::reset() {
    std::fill(arr_.begin(), arr_.end(), kUnreachable);
    std::fill(foot_.begin(), foot_.end(), kUnreachable);
    for (const TripId t : touched_trips_) {
        boarded_at_[t] = -1;
    }
    touched_trips_.clear();
    stats_ = {};
}

Time ConnectionScan::ready(StationId s) const noexcept {
    const Time by_train = s == origin_ ? arr_[s] : arr_[s] + net_->station(s).min_change;
    return std::min(by_train, foot_[s]);
}

void ConnectionScan::reach_by_train(StationId s, Time t, TrainParent parent, Time& target_bound,
                                    StationId target) {
    if (t >= arr_[s]) {
        return;
    }
    arr_[s] = t;
    arr_parent_[s] = parent;
    ++stats_.labels_improved;
    if (s == target) {
        target_bound = std::min(target_bound, t);
    }
    for (const auto& f : net_->footpaths_from(s)) {
        const Time walked = t + f.duration;
        if (walked < foot_[f.to]) {
            foot_[f.to] = walked;
            foot_parent_[f.to] = s;
            if (f.to == target) {
                target_bound = std::min(target_bound, walked);
            }
        }
    }
}

std::optional<Journey> ConnectionScan::earliest_arrival(const Query& q) {
    reset();
    origin_ = q.from;
    if (q.from == q.to) {
        return Journey{q.depart, {}};
    }
    Time target_bound = kUnreachable;
    arr_[q.from] = q.depart;
    for (const auto& f : net_->footpaths_from(q.from)) {
        foot_[f.to] = std::min(foot_[f.to], q.depart + f.duration);
        foot_parent_[f.to] = q.from;
        if (f.to == q.to) {
            target_bound = std::min(target_bound, foot_[f.to]);
        }
    }

    const auto conns = net_->connections();
    for (std::size_t i = net_->first_connection_at_or_after(q.depart); i < conns.size(); ++i) {
        const auto& c = conns[i];
        if (c.departure >= target_bound) {
            break;  // nothing departing now can arrive earlier than what we have
        }
        ++stats_.connections_scanned;
        auto& boarded = boarded_at_[c.trip];
        if (boarded < 0) {
            if (ready(c.from) > c.departure) {
                continue;
            }
            boarded = static_cast<std::int32_t>(c.seq);
            touched_trips_.push_back(c.trip);
        }
        reach_by_train(c.to, c.arrival,
                       TrainParent{c.trip, static_cast<std::uint32_t>(boarded), c.seq + 1},
                       target_bound, q.to);
    }
    if (std::min(arr_[q.to], foot_[q.to]) >= kUnreachable) {
        return std::nullopt;
    }
    return reconstruct(q);
}

Journey ConnectionScan::reconstruct(const Query& q) const {
    Journey j{q.depart, {}};
    StationId at = q.to;
    bool by_train = arr_[q.to] <= foot_[q.to];
    // Each step moves to a strictly earlier label, so this terminates.
    while (!(at == q.from && by_train)) {
        if (by_train) {
            const auto& p = arr_parent_[at];
            const auto& stops = net_->trip(p.trip).stops;
            const auto& board = stops[p.board_seq];
            const auto& alight = stops[p.alight_seq];
            j.legs.push_back(Leg{Leg::Kind::Train, board.station, alight.station, board.departure,
                                 alight.arrival, p.trip, p.board_seq, p.alight_seq});
            at = board.station;
            const Time via_train =
                at == q.from ? arr_[at] : arr_[at] + net_->station(at).min_change;
            by_train = via_train <= board.departure;
        } else {
            const StationId from = foot_parent_[at];
            const Time leave = arr_[from];
            j.legs.push_back(Leg{Leg::Kind::Walk, from, at, leave, foot_[at], std::nullopt, 0, 0});
            at = from;
            by_train = true;
        }
    }
    std::reverse(j.legs.begin(), j.legs.end());
    return j;
}

}  // namespace rjp
