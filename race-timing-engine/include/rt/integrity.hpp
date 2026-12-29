#pragma once

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

#include "rt/model.hpp"

namespace rt {

/// Something wrong with one runner's timing, in words a timekeeper can act on.
struct Finding {
    TagId tag = 0;
    BibNumber bib = 0;
    ReviewFlag flag = ReviewFlag::MissedMandatoryMat;
    std::string detail;
};

/// Every check the engine makes against one runner's crossings.
///
/// These are deliberately separate from the result builder: the same checks run again over a
/// loaded snapshot, which is how a challenged result is re-examined without re-timing the race.
[[nodiscard]] std::vector<Finding> audit(const Course& course, const Entrant& entrant,
                                         const Result& result,
                                         const std::vector<MatId>& untrusted_mats);

[[nodiscard]] std::vector<Finding> audit_all(const Course& course,
                                             const std::vector<Entrant>& entrants,
                                             const std::vector<Result>& results,
                                             const std::vector<MatId>& untrusted_mats);

/// Whether this entrant has to be seen at this mat. A relay runner only runs one leg, so only
/// the two mats that bracket it are theirs to cross; the rest of the course belongs to their
/// team-mates and a missing read there means nothing.
[[nodiscard]] bool mat_required(const Course& course, const Entrant& entrant, std::size_t index);

/// The fastest a runner went between two measured mats, in metres per second. Zero when there
/// are fewer than two measured splits.
[[nodiscard]] double fastest_segment_speed(const Course& course, const Result& result);

/// Each measured segment's speed divided by the median speed of this runner's own segments.
/// Needs at least three measured segments to say anything; otherwise empty.
[[nodiscard]] std::vector<double> segment_speed_ratios(const Course& course, const Result& result);

/// Counts of each flag across a field, for the audit report.
[[nodiscard]] std::vector<std::pair<ReviewFlag, std::size_t>> flag_counts(
    const std::vector<Finding>& findings);

}  // namespace rt
