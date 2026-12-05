#pragma once

#include <vector>

#include "rjp/journey.hpp"

namespace rjp {

/// All journeys worth showing on a departure board for a time window: for every
/// departure opportunity in [window_start, window_end] (counted backwards so later
/// departures win ties), keep a journey only if it arrives strictly earlier than every
/// later-departing one. The result is sorted by departure and has no dominated entries.
[[nodiscard]] std::vector<Journey> profile_search(const Network& net, StationId from, StationId to,
                                                  Time window_start, Time window_end);

}  // namespace rjp
