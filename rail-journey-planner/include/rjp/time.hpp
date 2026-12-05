#pragma once

#include <cstdint>
#include <limits>
#include <optional>
#include <string>
#include <string_view>

namespace rjp {

/// Seconds after midnight of the service day. Values past 24:00:00 are allowed, as in
/// GTFS, so a train leaving at 23:50 and arriving at 00:40 keeps increasing times.
using Time = std::int32_t;

inline constexpr Time kUnreachable = std::numeric_limits<Time>::max() / 4;

[[nodiscard]] constexpr Time hms(int h, int m, int s = 0) noexcept {
    return static_cast<Time>(h * 3600 + m * 60 + s);
}
[[nodiscard]] constexpr Time minutes(int m) noexcept { return static_cast<Time>(m * 60); }

/// Parses "HH:MM" or "HH:MM:SS" (hours may exceed 23). Returns nullopt on bad input.
[[nodiscard]] std::optional<Time> parse_time(std::string_view text);

/// Formats as "HH:MM" (or "HH:MM:SS" when seconds are non-zero). Times past midnight
/// are shown with a "+1" day marker, e.g. "00:40+1".
[[nodiscard]] std::string format_time(Time t);

/// Formats a duration as "1h 05m" / "42m".
[[nodiscard]] std::string format_duration(Time d);

}  // namespace rjp
