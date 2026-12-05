#include "rjp/reference.hpp"

#include <algorithm>

namespace rjp {

std::vector<Time> reference_arrivals(const Network& net, const Query& q) {
    const std::size_t n = net.station_count();
    std::vector<Time> arr(n, kUnreachable);
    std::vector<Time> foot(n, kUnreachable);
    std::vector<Time> ready(n, kUnreachable);

    arr[q.from] = q.depart;
    ready[q.from] = q.depart;
    for (const auto& f : net.footpaths_from(q.from)) {
        foot[f.to] = std::min(foot[f.to], q.depart + f.duration);
        ready[f.to] = std::min(ready[f.to], foot[f.to]);
    }
    const auto target = [&] { return q.from == q.to ? q.depart : std::min(arr[q.to], foot[q.to]); };

    std::vector<Time> result{target()};
    for (int k = 1; k <= q.max_trips; ++k) {
        std::vector<Time> next_arr = arr;
        for (const auto& trip : net.trips()) {
            bool on_board = false;
            for (const auto& st : trip.stops) {
                if (on_board) {
                    next_arr[st.station] = std::min(next_arr[st.station], st.arrival);
                }
                if (!on_board && ready[st.station] <= st.departure) {
                    on_board = true;
                }
            }
        }
        std::vector<Time> next_foot = foot;
        for (std::size_t s = 0; s < n; ++s) {
            if (next_arr[s] >= kUnreachable) {
                continue;
            }
            for (const auto& f : net.footpaths_from(static_cast<StationId>(s))) {
                next_foot[f.to] = std::min(next_foot[f.to], next_arr[s] + f.duration);
            }
        }
        arr = std::move(next_arr);
        foot = std::move(next_foot);
        for (std::size_t s = 0; s < n; ++s) {
            const auto sid = static_cast<StationId>(s);
            const Time by_train =
                sid == q.from ? arr[s]
                              : (arr[s] >= kUnreachable ? kUnreachable
                                                        : arr[s] + net.station(sid).min_change);
            ready[s] = std::min({ready[s], by_train, foot[s]});
        }
        result.push_back(target());
    }
    return result;
}

}  // namespace rjp
