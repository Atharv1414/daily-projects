#include "rt/clock.hpp"

#include <algorithm>
#include <array>
#include <cctype>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <string>
#include <string_view>
#include <vector>

namespace rt {

std::string format_duration(Millis duration) {
    const bool negative = duration < 0;
    const Millis magnitude = negative ? -duration : duration;
    const long long hours = static_cast<long long>(magnitude / kMillisPerHour);
    const long long minutes =
        static_cast<long long>((magnitude % kMillisPerHour) / kMillisPerMinute);
    const long long seconds =
        static_cast<long long>((magnitude % kMillisPerMinute) / kMillisPerSecond);
    const long long millis = static_cast<long long>(magnitude % kMillisPerSecond);
    std::array<char, 32> buffer{};
    std::snprintf(buffer.data(), buffer.size(), "%s%02lld:%02lld:%02lld.%03lld",
                  negative ? "-" : "", hours, minutes, seconds, millis);
    return std::string(buffer.data());
}

std::string format_time_of_day(Millis time) { return format_duration(time); }

Millis parse_time_of_day(std::string_view text) {
    int hours = 0;
    int minutes = 0;
    int seconds = 0;
    int millis = 0;
    std::size_t index = 0;
    auto number = [&](int& out, std::size_t digits) {
        int value = 0;
        std::size_t taken = 0;
        while (taken < digits && index < text.size() &&
               std::isdigit(static_cast<unsigned char>(text[index])) != 0) {
            value = value * 10 + (text[index] - '0');
            ++index;
            ++taken;
        }
        out = value;
        return taken > 0;
    };
    auto separator = [&](char expected) {
        if (index < text.size() && text[index] == expected) {
            ++index;
            return true;
        }
        return false;
    };

    if (!number(hours, 2) || !separator(':') || !number(minutes, 2) || !separator(':') ||
        !number(seconds, 2)) {
        return -1;
    }
    if (separator('.') && !number(millis, 3)) {
        return -1;
    }
    if (index != text.size() || minutes > 59 || seconds > 59) {
        return -1;
    }
    return hours * kMillisPerHour + minutes * kMillisPerMinute + seconds * kMillisPerSecond +
           millis;
}

namespace {

/// The fewest sync pulses a fitted piece may rest on.
constexpr std::size_t kMinSegmentSamples = 4;

struct Line {
    double offset_ms = 0.0;
    double drift_ppm = 0.0;
    Millis worst_residual = 0;
};

/// Least squares of (true - device) against device: the slope is the drift, the intercept the
/// offset. Working on the difference rather than on true time keeps the numbers small, so an
/// eight-hour race does not lose precision to a slope very close to one.
Line fit_line(std::span<const SyncSample> samples) {
    Line line;
    if (samples.empty()) {
        return line;
    }
    if (samples.size() == 1) {
        line.offset_ms =
            static_cast<double>(samples[0].true_time) - static_cast<double>(samples[0].device_time);
        return line;
    }

    double sum_x = 0.0;
    double sum_y = 0.0;
    for (const SyncSample& sample : samples) {
        sum_x += static_cast<double>(sample.device_time);
        sum_y += static_cast<double>(sample.true_time - sample.device_time);
    }
    const double count = static_cast<double>(samples.size());
    const double mean_x = sum_x / count;
    const double mean_y = sum_y / count;

    double covariance = 0.0;
    double variance = 0.0;
    for (const SyncSample& sample : samples) {
        const double dx = static_cast<double>(sample.device_time) - mean_x;
        covariance += dx * (static_cast<double>(sample.true_time - sample.device_time) - mean_y);
        variance += dx * dx;
    }
    const double slope = variance > 0.0 ? covariance / variance : 0.0;
    line.offset_ms = mean_y - slope * mean_x;
    line.drift_ppm = slope * 1e6;

    for (const SyncSample& sample : samples) {
        const double predicted = static_cast<double>(sample.device_time) + line.offset_ms +
                                 slope * static_cast<double>(sample.device_time);
        const double residual = std::abs(static_cast<double>(sample.true_time) - predicted);
        line.worst_residual =
            std::max(line.worst_residual, static_cast<Millis>(std::llround(residual)));
    }
    return line;
}

/// Splits the pulses where a step happened, recursively, until each piece is described by a line
/// or the budget runs out. The breakpoint is chosen by trying every position and keeping the one
/// whose worse half is best: a step shows up as a large residual on one side whatever else is
/// done, so the search finds it rather than guessing at it.
void fit_pieces(std::span<const SyncSample> samples, Millis tolerance, std::size_t budget,
                std::vector<ClockSegment>& out, Millis& worst) {
    const Line line = fit_line(samples);
    // A piece needs enough pulses to be a real fit. Two points lie on a line exactly, so a
    // search allowed to cut that finely would "explain" any clock, however bad, by chopping it
    // into pairs. Four is the smallest piece worth believing.
    const bool last_resort = budget <= 1 || samples.size() < 2 * kMinSegmentSamples;
    if (line.worst_residual <= tolerance || last_resort) {
        out.push_back(ClockSegment{samples.empty() ? 0 : samples.front().device_time,
                                   line.offset_ms, line.drift_ppm});
        worst = std::max(worst, line.worst_residual);
        return;
    }

    std::size_t best_split = 0;
    Millis best_cost = 0;
    for (std::size_t split = kMinSegmentSamples; split + kMinSegmentSamples <= samples.size();
         ++split) {
        const Millis cost = std::max(fit_line(samples.subspan(0, split)).worst_residual,
                                     fit_line(samples.subspan(split)).worst_residual);
        if (best_split == 0 || cost < best_cost) {
            best_split = split;
            best_cost = cost;
        }
    }
    if (best_split == 0 || best_cost >= line.worst_residual) {
        out.push_back(ClockSegment{samples.front().device_time, line.offset_ms, line.drift_ppm});
        worst = std::max(worst, line.worst_residual);
        return;
    }

    fit_pieces(samples.subspan(0, best_split), tolerance, budget - 1, out, worst);
    fit_pieces(samples.subspan(best_split), tolerance, budget - 1, out, worst);
}

}  // namespace

ClockModel ClockModel::fit(std::span<const SyncSample> samples, Millis tolerance,
                           std::size_t max_segments) {
    ClockModel model;
    model.samples_ = samples.size();
    if (samples.empty()) {
        model.segments_.push_back(ClockSegment{});
        return model;
    }

    std::vector<SyncSample> ordered(samples.begin(), samples.end());
    std::sort(ordered.begin(), ordered.end(), [](const SyncSample& left, const SyncSample& right) {
        return left.device_time < right.device_time;
    });

    fit_pieces(ordered, tolerance, std::max<std::size_t>(max_segments, 1), model.segments_,
               model.worst_residual_);
    std::sort(model.segments_.begin(), model.segments_.end(),
              [](const ClockSegment& left, const ClockSegment& right) {
                  return left.from_device_time < right.from_device_time;
              });
    return model;
}

std::vector<Millis> ClockModel::breakpoints() const {
    std::vector<Millis> points;
    for (std::size_t index = 1; index < segments_.size(); ++index) {
        points.push_back(segments_[index].from_device_time);
    }
    return points;
}

Millis ClockModel::correct(Millis device_time) const {
    if (segments_.empty()) {
        return device_time;
    }
    const ClockSegment* chosen = &segments_.front();
    for (const ClockSegment& segment : segments_) {
        if (device_time >= segment.from_device_time) {
            chosen = &segment;
        }
    }
    const double adjusted = static_cast<double>(device_time) + chosen->offset_ms +
                            chosen->drift_ppm * 1e-6 * static_cast<double>(device_time);
    return static_cast<Millis>(std::llround(adjusted));
}

}  // namespace rt
