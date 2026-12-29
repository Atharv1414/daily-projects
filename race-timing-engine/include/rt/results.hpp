#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

#include "rt/clock.hpp"
#include "rt/model.hpp"

namespace rt {

/// Settings that decide how generous the engine is with incomplete data.
struct JudgingPolicy {
    /// Fill a gap between two measured splits by interpolating on distance.
    bool estimate_missing_splits = true;
    /// Publish a time built partly from estimates, marked provisional, rather than withhold it.
    bool publish_provisional = true;
    /// A mat clock this far from its fitted line makes every result through it reviewable.
    Millis clock_tolerance = 120;
};

struct ClockHealth {
    MatId mat = 0;
    bool trustworthy = true;
};

/// Builds results from crossings: splits in course order, chip and gun times, missing-split
/// estimates, and the status and flags that decide whether a time can be published.
class ResultBuilder {
  public:
    ResultBuilder(const Course& course, const std::vector<Entrant>& entrants,
                  JudgingPolicy policy = {});

    /// Marks a mat's clock as not describable by a straight line, so results that pass through
    /// it are held for review.
    void set_clock_untrusted(MatId mat);

    /// One result per entrant, in bib order. Entrants with no reads come back as DidNotStart.
    [[nodiscard]] std::vector<Result> build(
        const std::unordered_map<TagId, std::vector<Split>>& crossings) const;

    /// Relay teams: the legs joined into one team time, with handovers checked.
    struct TeamResult {
        std::uint32_t team = 0;
        std::string club;
        Millis elapsed = 0;
        std::uint8_t legs_completed = 0;
        bool complete = false;
        /// A leg that started before the one before it finished: two runners on the course.
        bool overlapping_legs = false;
    };
    [[nodiscard]] std::vector<TeamResult> relay_teams(const std::vector<Result>& results) const;

  private:
    Result build_one(const Entrant& entrant, const std::vector<Split>* crossings) const;
    void estimate_gaps(Result& result) const;
    void judge(Result& result, const Entrant& entrant) const;

    const Course* course_;
    const std::vector<Entrant>* entrants_;
    JudgingPolicy policy_;
    std::vector<MatId> untrusted_;
};

/// Chip times grouped by how they were obtained, for the engine's own report.
struct ResultTotals {
    std::size_t finished = 0;
    std::size_t provisional = 0;
    std::size_t under_review = 0;
    std::size_t did_not_finish = 0;
    std::size_t did_not_start = 0;
    std::size_t estimated_splits = 0;
    std::size_t missing_splits = 0;
};

[[nodiscard]] ResultTotals summarise(const std::vector<Result>& results);

}  // namespace rt
