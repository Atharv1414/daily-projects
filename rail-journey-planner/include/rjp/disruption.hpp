#pragma once

#include <span>
#include <string>
#include <variant>
#include <vector>

#include "rjp/network.hpp"

namespace rjp {

/// The train does not run at all.
struct CancelTrip {
    std::string trip_id;
};

/// The train is late from `from_station` onwards. Each later call recovers up to
/// `recovery_per_call` seconds of the delay (timetable allowances), never going early.
struct DelayTrip {
    std::string trip_id;
    std::string from_station;
    Time delay = 0;
    Time recovery_per_call = 0;
};

/// The station is closed: trains run through without calling and its footpaths close.
struct CloseStation {
    std::string station_code;
};

using Disruption = std::variant<CancelTrip, DelayTrip, CloseStation>;

struct DisruptionReport {
    std::size_t trips_cancelled = 0;
    std::size_t trips_delayed = 0;
    std::size_t calls_removed = 0;
    std::size_t trips_dropped_too_short = 0;
};

/// Returns a new Network with the disruptions applied; the base network is untouched,
/// so queries already running against it keep a consistent view. Unknown trip or station
/// ids are reported as errors rather than silently ignored.
[[nodiscard]] Result<Network> apply_disruptions(const Network& base,
                                                std::span<const Disruption> disruptions,
                                                DisruptionReport* report = nullptr);

/// Parses "cancel:1S07", "delay:1S07:YRK:25" (minutes, optional ":recovery-min") or
/// "close:DON".
[[nodiscard]] Result<Disruption> parse_disruption(const std::string& text);

}  // namespace rjp
