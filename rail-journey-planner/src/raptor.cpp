#include "rjp/raptor.hpp"

#include <algorithm>

namespace rjp {

Raptor::Raptor(const Network& net)
    : net_(&net),
      best_arr_(net.station_count(), kUnreachable),
      best_foot_(net.station_count(), kUnreachable),
      marked_(net.station_count(), 0),
      route_start_(net.routes().size(), -1) {}

void Raptor::start_round(int k) {
    const auto idx = static_cast<std::size_t>(k);
    if (rounds_.size() <= idx) {
        rounds_.resize(idx + 1);
    }
    auto& cur = rounds_[idx];
    if (k == 0) {
        cur.assign(net_->station_count(), Label{});
        return;
    }
    cur = rounds_[idx - 1];
    for (auto& label : cur) {
        if (label.arr_via != Via::None) {
            label.arr_via = Via::Inherited;
        }
        if (label.foot_via != Via::None) {
            label.foot_via = Via::Inherited;
        }
    }
}

std::vector<Journey> Raptor::pareto(const Query& q) {
    q_ = q;
    stats_ = {};
    std::fill(best_arr_.begin(), best_arr_.end(), kUnreachable);
    std::fill(best_foot_.begin(), best_foot_.end(), kUnreachable);
    std::fill(marked_.begin(), marked_.end(), 0);
    marked_list_.clear();
    target_bound_ = kUnreachable;

    std::vector<Journey> result;
    if (q.from == q.to) {
        result.push_back(Journey{q.depart, {}});
        return result;
    }

    start_round(0);
    auto& r0 = rounds_[0];
    r0[q.from].arr = q.depart;
    r0[q.from].ready = q.depart;
    r0[q.from].arr_via = Via::Origin;
    best_arr_[q.from] = q.depart;
    marked_[q.from] = 1;
    marked_list_.push_back(q.from);
    relax_footpaths(0, {q.from});
    if (r0[q.to].foot_via == Via::Walk) {
        result.push_back(reconstruct(q, 0, false));
    }

    for (int k = 1; k <= q.max_trips && !marked_list_.empty(); ++k) {
        start_round(k);
        stats_.rounds = k;
        scan_routes(k);
        const auto& cur = rounds_[static_cast<std::size_t>(k)][q.to];
        const bool train_new = cur.arr_via == Via::Train;
        const bool walk_new = cur.foot_via == Via::Walk;
        if (train_new || walk_new) {
            const bool via_train = train_new && (!walk_new || cur.arr <= cur.foot);
            result.push_back(reconstruct(q, k, via_train));
        }
    }
    return result;
}

void Raptor::scan_routes(int k) {
    const auto& prev = rounds_[static_cast<std::size_t>(k - 1)];
    auto& cur = rounds_[static_cast<std::size_t>(k)];

    // Collect routes through marked stations, remembering the earliest marked index.
    routes_to_scan_.clear();
    for (const StationId s : marked_list_) {
        marked_[s] = 0;
        for (const auto& rs : net_->routes_at(s)) {
            auto& start = route_start_[rs.route];
            if (start < 0) {
                routes_to_scan_.push_back(rs.route);
                start = rs.index;
            } else {
                start = std::min<std::int64_t>(start, rs.index);
            }
        }
    }
    marked_list_.clear();

    std::vector<StationId> improved;
    for (const RouteId r : routes_to_scan_) {
        const auto& route = net_->routes()[r];
        const auto first = static_cast<std::size_t>(route_start_[r]);
        route_start_[r] = -1;
        ++stats_.routes_scanned;

        std::int64_t trip_pos = -1;  // index into route.trips
        std::uint32_t board_seq = 0;
        for (std::size_t i = first; i < route.stations.size(); ++i) {
            ++stats_.stops_visited;
            const StationId p = route.stations[i];
            if (trip_pos >= 0) {
                const TripId t = route.trips[static_cast<std::size_t>(trip_pos)];
                const Time a = net_->trip(t).stops[i].arrival;
                if (a < std::min(best_arr_[p], target_bound_)) {
                    auto& label = cur[p];
                    label.arr = a;
                    label.arr_via = Via::Train;
                    label.trip = t;
                    label.board_seq = board_seq;
                    label.alight_seq = static_cast<std::uint32_t>(i);
                    label.ready = std::min(label.ready, a + net_->station(p).min_change);
                    best_arr_[p] = a;
                    if (p == q_.to) {
                        target_bound_ = std::min(target_bound_, a);
                    }
                    if (!marked_[p]) {
                        marked_[p] = 1;
                        marked_list_.push_back(p);
                        improved.push_back(p);
                    }
                }
            }
            // Can we catch an earlier trip of this route here?
            const Time ready = prev[p].ready;
            if (ready >= kUnreachable) {
                continue;
            }
            const auto& trips = route.trips;
            const auto end = trip_pos >= 0 ? trips.begin() + trip_pos : trips.end();
            const auto it = std::lower_bound(trips.begin(), end, ready, [&](TripId t, Time value) {
                return net_->trip(t).stops[i].departure < value;
            });
            if (it != end) {
                trip_pos = it - trips.begin();
                board_seq = static_cast<std::uint32_t>(i);
            }
        }
    }
    relax_footpaths(k, improved);
}

void Raptor::relax_footpaths(int k, const std::vector<StationId>& improved) {
    auto& cur = rounds_[static_cast<std::size_t>(k)];
    for (const StationId s : improved) {
        for (const auto& f : net_->footpaths_from(s)) {
            const Time walked = cur[s].arr + f.duration;
            if (walked < std::min(best_foot_[f.to], target_bound_)) {
                auto& label = cur[f.to];
                label.foot = walked;
                label.foot_via = Via::Walk;
                label.walk_from = s;
                label.ready = std::min(label.ready, walked);
                best_foot_[f.to] = walked;
                if (f.to == q_.to) {
                    target_bound_ = std::min(target_bound_, walked);
                }
                if (!marked_[f.to]) {
                    marked_[f.to] = 1;
                    marked_list_.push_back(f.to);
                }
            }
        }
    }
}

Journey Raptor::reconstruct(const Query& q, int k, bool via_train) const {
    Journey j{q.depart, {}};
    StationId at = q.to;
    int round = k;
    for (;;) {
        // Walk back through inherited labels to the round that created this one.
        while (round > 0) {
            const auto& l = rounds_[static_cast<std::size_t>(round)][at];
            const Via v = via_train ? l.arr_via : l.foot_via;
            if (v != Via::Inherited) {
                break;
            }
            --round;
        }
        const auto& l = rounds_[static_cast<std::size_t>(round)][at];
        const Via v = via_train ? l.arr_via : l.foot_via;
        if (v == Via::Origin) {
            break;
        }
        if (v == Via::Walk) {
            const StationId from = l.walk_from;
            const Time leave = rounds_[static_cast<std::size_t>(round)][from].arr;
            j.legs.push_back(Leg{Leg::Kind::Walk, from, at, leave, l.foot, std::nullopt, 0, 0});
            at = from;
            via_train = true;
            continue;
        }
        // Train leg boarded using a round-(k-1) label.
        const auto& stops = net_->trip(l.trip).stops;
        const auto& board = stops[l.board_seq];
        j.legs.push_back(Leg{Leg::Kind::Train, board.station, at, board.departure, l.arr, l.trip,
                             l.board_seq, l.alight_seq});
        at = board.station;
        --round;
        const auto& b = rounds_[static_cast<std::size_t>(round)][at];
        const Time via_arr = b.arr_via == Via::Origin || (at == q.from && b.arr == q.depart)
                                 ? b.arr
                                 : b.arr + net_->station(at).min_change;
        via_train = via_arr <= board.departure && b.arr_via != Via::None;
    }
    std::reverse(j.legs.begin(), j.legs.end());
    return j;
}

}  // namespace rjp
