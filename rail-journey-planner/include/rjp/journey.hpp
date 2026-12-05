#pragma once

#include <optional>
#include <string>
#include <vector>

#include "rjp/network.hpp"

namespace rjp {

/// "Leave `from` no earlier than `depart`, get to `to` as early as possible."
struct Query {
    StationId from = 0;
    StationId to = 0;
    Time depart = 0;
    int max_trips = 8;  ///< Upper bound on trains used (RAPTOR rounds).
};

struct Leg {
    enum class Kind { Train, Walk };
    Kind kind = Kind::Train;
    StationId from = 0;
    StationId to = 0;
    Time departure = 0;
    Time arrival = 0;
    std::optional<TripId> trip;  ///< Set for train legs.
    std::uint32_t board_seq = 0;
    std::uint32_t alight_seq = 0;
};

struct Journey {
    Time query_time = 0;
    std::vector<Leg> legs;

    [[nodiscard]] Time departure() const noexcept {
        return legs.empty() ? query_time : legs.front().departure;
    }
    [[nodiscard]] Time arrival() const noexcept {
        return legs.empty() ? query_time : legs.back().arrival;
    }
    [[nodiscard]] int trains() const noexcept;
    [[nodiscard]] int changes() const noexcept { return trains() > 0 ? trains() - 1 : 0; }
};

/// Spare time at the tightest change, beyond the station's minimum connection time.
/// nullopt when the journey has no train-to-train change.
[[nodiscard]] std::optional<Time> tightest_slack(const Network& net, const Journey& j);

/// Checks a journey against the timetable and the interchange rules shared by every
/// algorithm. Returns an empty string when the journey is valid, otherwise the reason.
/// Used by the tests as an independent check on reconstructed journeys.
[[nodiscard]] std::string check_journey(const Network& net, const Query& q, const Journey& j);

/// Multi-line, human-readable itinerary.
[[nodiscard]] std::string format_journey(const Network& net, const Journey& j);

}  // namespace rjp
