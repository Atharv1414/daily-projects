#include "rt/integrity.hpp"

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <map>
#include <string>
#include <vector>

namespace rt {
namespace {

std::string describe_speed(double metres_per_second) {
    std::array<char, 64> buffer{};
    const double minutes_per_km =
        metres_per_second > 0.0 ? 1000.0 / (metres_per_second * 60.0) : 0.0;
    std::snprintf(buffer.data(), buffer.size(), "%.2f m/s (%.2f min/km)", metres_per_second,
                  minutes_per_km);
    return std::string(buffer.data());
}

/// A chip crossing one mat twice, far enough apart that it cannot be a re-read.
constexpr Millis kClonedTagGap = 5 * kMillisPerMinute;
/// How much the gap between the two sets of crossings may vary before they stop looking like
/// one runner following another.
constexpr Millis kClonedOffsetSpread = 12 * kMillisPerMinute;
/// How much faster than their own median pace a runner may cover one segment. Natural variation
/// over five kilometres is a few per cent; half as fast again is somebody who left the course.
constexpr double kPaceRatioLimit = 1.5;

}  // namespace

bool mat_required(const Course& course, const Entrant& entrant, std::size_t index) {
    if (index >= course.mats.size()) {
        return false;
    }
    if (entrant.division == Division::Relay) {
        const std::size_t first = entrant.leg > 0 ? entrant.leg - 1U : 0U;
        return index == first || index == first + 1;
    }
    return course.mats[index].mandatory;
}

double fastest_segment_speed(const Course& course, const Result& result) {
    double fastest = 0.0;
    const Split* previous = nullptr;
    double previous_metres = 0.0;
    for (std::size_t index = 0; index < result.splits.size(); ++index) {
        const Split& split = result.splits[index];
        if (split.source != SplitSource::Measured) {
            continue;
        }
        const double metres = course.mats[index].metres;
        if (previous != nullptr) {
            const Millis elapsed = split.time_of_day - previous->time_of_day;
            const double distance = metres - previous_metres;
            if (elapsed > 0 && distance > 0.0) {
                const double speed = distance / (static_cast<double>(elapsed) /
                                                 static_cast<double>(kMillisPerSecond));
                fastest = std::max(fastest, speed);
            }
        }
        previous = &split;
        previous_metres = metres;
    }
    return fastest;
}

std::vector<double> segment_speed_ratios(const Course& course, const Result& result) {
    std::vector<double> speeds;
    const Split* previous = nullptr;
    double previous_metres = 0.0;
    for (std::size_t index = 0; index < result.splits.size(); ++index) {
        const Split& split = result.splits[index];
        if (split.source != SplitSource::Measured) {
            continue;
        }
        const double metres = course.mats[index].metres;
        if (previous != nullptr) {
            const Millis elapsed = split.time_of_day - previous->time_of_day;
            const double distance = metres - previous_metres;
            if (elapsed > 0 && distance > 0.0) {
                speeds.push_back(distance / (static_cast<double>(elapsed) /
                                             static_cast<double>(kMillisPerSecond)));
            }
        }
        previous = &split;
        previous_metres = metres;
    }
    if (speeds.size() < 3) {
        return {};
    }

    // The median, not the mean: the cut segment is itself in the list, and an average would be
    // dragged towards it and so excuse it.
    std::vector<double> sorted = speeds;
    std::sort(sorted.begin(), sorted.end());
    const double median = sorted[sorted.size() / 2];
    if (median <= 0.0) {
        return {};
    }
    std::vector<double> ratios;
    ratios.reserve(speeds.size());
    for (const double speed : speeds) {
        ratios.push_back(speed / median);
    }
    return ratios;
}

std::vector<Finding> audit(const Course& course, const Entrant& entrant, const Result& result,
                           const std::vector<MatId>& untrusted_mats) {
    std::vector<Finding> findings;
    const auto note = [&](ReviewFlag flag, std::string detail) {
        findings.push_back(Finding{result.tag, result.bib, flag, std::move(detail)});
    };

    const bool started = result.splits.front().source != SplitSource::Missing;
    const bool finished = result.splits.back().source == SplitSource::Measured;
    if (!started && !finished) {
        return findings;  // Never seen: a non-starter, not a case to answer.
    }

    // A mandatory mat with nothing at all, not even an interpolated time, means the runner has
    // not shown they covered the course. A missing optional mat is just a missing split.
    for (std::size_t index = 0; index < result.splits.size(); ++index) {
        const Mat& mat = course.mats[index];
        // The start mat is left out: a runner missed in the crowd at the start is given gun
        // time, which is never faster than the truth, and marked provisional. Holding those
        // results would bury a timekeeper in cases where the right answer is already known.
        if (index > 0 && mat_required(course, entrant, index) &&
            result.splits[index].source == SplitSource::Missing && finished) {
            note(ReviewFlag::MissedMandatoryMat, "no read at " + mat.name);
        }
    }

    // Times must increase along the course. Out of order usually means a mat clock is wrong, or
    // that two chips with the same number are on the course.
    Millis previous_time = 0;
    bool have_previous = false;
    for (const Split& split : result.splits) {
        if (split.source == SplitSource::Missing) {
            continue;
        }
        if (have_previous && split.time_of_day < previous_time) {
            const Mat* mat = course.find(split.mat);
            note(ReviewFlag::TimesOutOfOrder,
                 std::string("time at ") + (mat != nullptr ? mat->name : "a mat") + " is " +
                     format_duration(previous_time - split.time_of_day) + " before the one before");
        }
        previous_time = split.time_of_day;
        have_previous = true;
    }

    if (finished && started && result.chip_time < 0) {
        note(ReviewFlag::FinishBeforeStart,
             "finish is " + format_duration(-result.chip_time) + " before the start");
    }

    const double speed = fastest_segment_speed(course, result);
    if (speed > course.fastest_metres_per_second) {
        note(ReviewFlag::ImpossiblePace, "fastest segment at " + describe_speed(speed) +
                                             ", limit " +
                                             describe_speed(course.fastest_metres_per_second));
    }

    // A world-record limit only catches the clumsy. A course cut leaves a pace that is
    // believable in itself and only looks wrong beside the rest of this runner's own race.
    const std::vector<double> ratios = segment_speed_ratios(course, result);
    if (!ratios.empty()) {
        const double fastest_ratio = *std::max_element(ratios.begin(), ratios.end());
        if (fastest_ratio > kPaceRatioLimit) {
            std::array<char, 96> detail{};
            std::snprintf(detail.data(), detail.size(),
                          "one segment at %.2f times the pace of the rest of their race",
                          fastest_ratio);
            note(ReviewFlag::PaceOutOfKeeping, std::string(detail.data()));
        }
    }

    // A chip read where its owner was not is common and usually harmless. A chip read right
    // through the race, twice, is a cloned number: the second set of crossings then sits at
    // several mats a consistent distance away, which one stray read never does.
    if (!result.duplicates.empty()) {
        std::map<MatId, Millis> offsets;
        for (const Split& duplicate : result.duplicates) {
            const Split* original = result.split(duplicate.mat);
            if (original == nullptr || original->source != SplitSource::Measured) {
                continue;
            }
            // How far the surplus crossing sits from the runner's own, in either direction: a
            // chain may take the second runner's crossing at one mat and the first runner's at
            // another, so the sign says nothing and only the distance matters.
            const Millis gap = duplicate.time_of_day - original->time_of_day;
            const Millis distance = gap < 0 ? -gap : gap;
            if (distance > kClonedTagGap) {
                offsets.emplace(duplicate.mat, distance);
            }
        }

        Millis smallest = 0;
        Millis largest = 0;
        bool first_offset = true;
        for (const auto& [mat, gap] : offsets) {
            (void)mat;
            smallest = first_offset ? gap : std::min(smallest, gap);
            largest = first_offset ? gap : std::max(largest, gap);
            first_offset = false;
        }
        // A second runner keeps roughly the same distance behind all race. Stray reads at two
        // mats, by contrast, are hours apart and tell no consistent story.
        const bool cloned = offsets.size() >= 2 && largest - smallest <= kClonedOffsetSpread;
        if (cloned) {
            note(ReviewFlag::ClonedTag,
                 "a second set of crossings at " + std::to_string(offsets.size()) + " mats, " +
                     format_duration(smallest) + " to " + format_duration(largest) + " away");
        } else {
            const Mat* mat = course.find(result.duplicates.front().mat);
            note(ReviewFlag::SurplusRead, std::to_string(result.duplicates.size()) +
                                              " read(s) away from the crossing, at " +
                                              (mat != nullptr ? mat->name : "a mat"));
        }
    }

    for (const MatId mat_id : untrusted_mats) {
        const Split* split = result.split(mat_id);
        if (split != nullptr && split->source == SplitSource::Measured) {
            const Mat* mat = course.find(mat_id);
            note(ReviewFlag::UntrustedMatClock, std::string("the clock at ") +
                                                    (mat != nullptr ? mat->name : "a mat") +
                                                    " could not be corrected");
        }
    }

    return findings;
}

std::vector<Finding> audit_all(const Course& course, const std::vector<Entrant>& entrants,
                               const std::vector<Result>& results,
                               const std::vector<MatId>& untrusted_mats) {
    std::map<TagId, const Entrant*> by_tag;
    for (const Entrant& entrant : entrants) {
        by_tag[entrant.tag] = &entrant;
    }
    static const Entrant kUnknown{};

    std::vector<Finding> findings;
    for (const Result& result : results) {
        const auto it = by_tag.find(result.tag);
        for (Finding& finding :
             audit(course, it != by_tag.end() ? *it->second : kUnknown, result, untrusted_mats)) {
            findings.push_back(std::move(finding));
        }
    }
    return findings;
}

std::vector<std::pair<ReviewFlag, std::size_t>> flag_counts(const std::vector<Finding>& findings) {
    std::map<std::uint8_t, std::size_t> counts;
    for (const Finding& finding : findings) {
        ++counts[static_cast<std::uint8_t>(finding.flag)];
    }
    std::vector<std::pair<ReviewFlag, std::size_t>> ordered;
    ordered.reserve(counts.size());
    for (const auto& [flag, count] : counts) {
        ordered.emplace_back(static_cast<ReviewFlag>(flag), count);
    }
    std::sort(ordered.begin(), ordered.end(),
              [](const auto& left, const auto& right) { return left.second > right.second; });
    return ordered;
}

}  // namespace rt
