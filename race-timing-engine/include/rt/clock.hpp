#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace rt {

/// Race-day times are kept as whole milliseconds since midnight. A chip time is a duration in
/// the same unit. Integers avoid the rounding arguments that floating-point seconds invite when
/// a result is challenged: two engines agreeing to the millisecond is a checkable claim.
using Millis = std::int64_t;

inline constexpr Millis kMillisPerSecond = 1000;
inline constexpr Millis kMillisPerMinute = 60 * kMillisPerSecond;
inline constexpr Millis kMillisPerHour = 60 * kMillisPerMinute;

/// "01:23:45.678" for a duration. Durations in this sport are never negative in results, but a
/// negative one can appear mid-calculation and must stay readable rather than wrap.
[[nodiscard]] std::string format_duration(Millis duration);

/// "09:30:12.345" for a time of day.
[[nodiscard]] std::string format_time_of_day(Millis time);

/// Parses "hh:mm:ss" or "hh:mm:ss.mmm". Returns -1 if the text is not a time.
[[nodiscard]] Millis parse_time_of_day(std::string_view text);

/// One mat clock against the reference: a timing point reports when it *thinks* a sync pulse
/// arrived, and the pulse's true time is known. Mat clocks are cheap, so they sit a little way
/// off and then drift, which over four hours is worth whole seconds.
struct SyncSample {
    Millis true_time = 0;
    Millis device_time = 0;
};

/// One straight line from device time to true time, in force from `from_device_time` onwards.
struct ClockSegment {
    Millis from_device_time = 0;
    double offset_ms = 0.0;
    double drift_ppm = 0.0;
};

/// How a mat's clock relates to the reference clock, fitted from its sync pulses.
///
/// Least squares on the pulses, because a single pair cannot tell an offset from a drift. A
/// clock that *steps* — somebody nudges the box, or it takes a correction from a phone network
/// mid-race — cannot be described by one line at all, and the naive answer is to throw the mat
/// away. Throwing it away costs every runner on the course their split and, if the mat is
/// mandatory, their result. So when one line leaves a large residual the pulses are split at the
/// best breakpoint and each piece fitted on its own. Only a clock that no small number of lines
/// can describe is refused.
class ClockModel {
  public:
    ClockModel() = default;

    /// Fits the clock, splitting it into pieces if one line will not do.
    /// `tolerance` is how far a pulse may sit from its line before a split is tried.
    [[nodiscard]] static ClockModel fit(std::span<const SyncSample> samples, Millis tolerance = 120,
                                        std::size_t max_segments = 3);

    [[nodiscard]] Millis correct(Millis device_time) const;

    /// The first piece's offset and drift, which is the whole story for a clock that behaved.
    [[nodiscard]] double offset_ms() const noexcept {
        return segments_.empty() ? 0.0 : segments_.front().offset_ms;
    }
    [[nodiscard]] double drift_ppm() const noexcept {
        return segments_.empty() ? 0.0 : segments_.front().drift_ppm;
    }
    [[nodiscard]] const std::vector<ClockSegment>& segments() const noexcept { return segments_; }
    /// Where the clock stepped, in device time. Empty for a clock that only drifted.
    [[nodiscard]] std::vector<Millis> breakpoints() const;
    /// Largest distance between a sample and its own piece, in milliseconds.
    [[nodiscard]] Millis worst_residual() const noexcept { return worst_residual_; }
    [[nodiscard]] std::size_t samples() const noexcept { return samples_; }
    /// A clock even a few lines cannot describe: the mat's times are not safe to publish.
    [[nodiscard]] bool trustworthy(Millis tolerance = 120) const noexcept {
        return samples_ >= 2 && worst_residual_ <= tolerance;
    }

  private:
    std::vector<ClockSegment> segments_;
    Millis worst_residual_ = 0;
    std::size_t samples_ = 0;
};

}  // namespace rt
