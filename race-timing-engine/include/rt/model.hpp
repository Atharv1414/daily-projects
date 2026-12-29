#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "rt/clock.hpp"

namespace rt {

using TagId = std::uint32_t;
using MatId = std::uint16_t;
using BibNumber = std::uint32_t;

/// A timing point on the course: a set of mats under a gantry, with several antennas.
struct Mat {
    MatId id = 0;
    std::string name;
    /// Where it sits, in metres from the start line.
    double metres = 0.0;
    /// A runner who misses a mandatory mat has not proved they ran the course.
    bool mandatory = true;
    /// How long a crossing takes at a walk: two reads this far apart are two crossings, not one.
    Millis reread_window = 6 * kMillisPerSecond;
};

/// The course: its mats in order, plus the rules a result is judged against.
struct Course {
    std::string name;
    std::vector<Mat> mats;
    /// When the gun went. Gun time is measured from here, chip time from the start mat.
    Millis gun_time = 0;
    /// A runner still on the course after this is recorded as a non-finisher.
    Millis cut_off = 4 * kMillisPerHour;
    /// Nobody covers ground faster than this. Used to spot a cut course or a cloned chip.
    double fastest_metres_per_second = 7.0;

    [[nodiscard]] const Mat* find(MatId id) const;
    [[nodiscard]] const Mat& start() const;
    [[nodiscard]] const Mat& finish() const;
    [[nodiscard]] double distance_metres() const;
};

enum class Division : std::uint8_t { Open, Wheelchair, Relay };

/// An entrant. Age category is taken at race day, as the rules require.
struct Entrant {
    TagId tag = 0;
    BibNumber bib = 0;
    std::string name;
    std::string club;
    std::string category;  // "SM", "V40W", ...
    Division division = Division::Open;
    /// Relay entrants share a team; one runner is on the course at a time.
    std::uint32_t team = 0;
    std::uint8_t leg = 0;
    /// Seeded runners start at the front and so lose less time to the crowd.
    bool elite = false;
};

/// A single antenna report, exactly as the mat hardware sends it.
struct TagRead {
    TagId tag = 0;
    MatId mat = 0;
    std::uint8_t antenna = 0;
    std::int16_t rssi_dbm = -60;
    /// The mat's own clock, uncorrected.
    Millis device_time = 0;
};

enum class SplitSource : std::uint8_t {
    /// A mat read, after de-duplication.
    Measured,
    /// No read, but the runner was seen before and after: the time is worked out from pace.
    Estimated,
    /// No read and nothing to interpolate from.
    Missing,
};

struct Split {
    MatId mat = 0;
    Millis time_of_day = 0;
    SplitSource source = SplitSource::Missing;
    /// How many raw reads were collapsed into this crossing.
    std::uint16_t reads = 0;
    std::int16_t best_rssi_dbm = 0;
};

enum class ResultStatus : std::uint8_t {
    Finished,
    /// Started, did not reach the finish mat before the cut-off.
    DidNotFinish,
    /// Entered, never crossed the start.
    DidNotStart,
    /// Finished, but the timing is not safe to publish: see the flags.
    UnderReview,
};

/// Why a result cannot be published as it stands. Several can apply at once.
enum class ReviewFlag : std::uint8_t {
    MissedMandatoryMat,
    ImpossiblePace,
    /// A segment far faster than the rest of this runner's own race: the usual sign of a course
    /// cut, which a world-record limit never catches because the cut leaves a believable pace.
    PaceOutOfKeeping,
    TimesOutOfOrder,
    ClonedTag,
    /// A read at a mat the runner was not crossing: a chip in a bag by the gantry, or last
    /// year's number on a spectator. Noted against the result but does not hold it.
    SurplusRead,
    UntrustedMatClock,
    FinishBeforeStart,
};

[[nodiscard]] std::string_view to_string(ReviewFlag flag);

/// Whether a flag is serious enough to keep a time off the published results. A surplus read is
/// worth recording and worth nobody's Monday morning.
[[nodiscard]] bool holds_result(ReviewFlag flag);
[[nodiscard]] std::string_view to_string(ResultStatus status);
[[nodiscard]] std::string_view to_string(SplitSource source);

struct Result {
    TagId tag = 0;
    BibNumber bib = 0;
    /// One per mandatory and optional mat, in course order, measured or not.
    std::vector<Split> splits;
    /// Further crossings at a mat that was already crossed. One chip should cross each mat once
    /// on a course without laps, so these are kept rather than thrown away: they are the
    /// evidence that a chip has been cloned.
    std::vector<Split> duplicates;
    ResultStatus status = ResultStatus::DidNotStart;
    std::vector<ReviewFlag> flags;
    /// Finish minus start mat. 0 when there is no finish.
    Millis chip_time = 0;
    /// Finish minus the gun.
    Millis gun_time = 0;
    /// True when any split used to build the time was estimated rather than measured.
    bool provisional = false;

    [[nodiscard]] const Split* split(MatId mat) const;
    [[nodiscard]] bool has_flag(ReviewFlag flag) const;
    /// Publishable as an official time: finished, with nothing serious outstanding and no part
    /// of the time worked out rather than measured.
    [[nodiscard]] bool official() const;
};

}  // namespace rt
