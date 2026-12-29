#include "rt/integrity.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <vector>

#include "fixtures.hpp"
#include "rt/results.hpp"

namespace rt {
namespace {

using testing::at;
using testing::measured;
using testing::runner;

Result make_result(const Course& course, std::vector<Split> crossings, const Entrant& entrant) {
    const std::vector<Entrant> entrants{entrant};
    const ResultBuilder builder(course, entrants);
    std::unordered_map<TagId, std::vector<Split>> map;
    map[entrant.tag] = std::move(crossings);
    return builder.build(map).front();
}

bool has(const std::vector<Finding>& findings, ReviewFlag flag) {
    return std::any_of(findings.begin(), findings.end(),
                       [flag](const Finding& finding) { return finding.flag == flag; });
}

TEST(Integrity, ACleanRunHasNothingToAnswer) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    const Result result = make_result(course,
                                      {measured(1, at(0, 0)), measured(2, at(13, 0)),
                                       measured(3, at(25, 0)), measured(4, at(50, 0))},
                                      entrant);
    EXPECT_TRUE(audit(course, entrant, result, {}).empty());
}

TEST(Integrity, AMissingMandatoryMatIsAFinding) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    // Seen at the start and the finish only: 5K is mandatory and cannot be interpolated away.
    JudgingPolicy policy;
    policy.estimate_missing_splits = false;
    const std::vector<Entrant> entrants{entrant};
    const ResultBuilder builder(course, entrants, policy);
    std::unordered_map<TagId, std::vector<Split>> map;
    map[1] = {measured(1, at(0, 0)), measured(4, at(50, 0))};
    const Result result = builder.build(map).front();

    const std::vector<Finding> findings = audit(course, entrant, result, {});
    EXPECT_TRUE(has(findings, ReviewFlag::MissedMandatoryMat));
    // The optional mat is missing too, and that is not held against anyone.
    EXPECT_EQ(std::count_if(findings.begin(), findings.end(),
                            [](const Finding& finding) {
                                return finding.flag == ReviewFlag::MissedMandatoryMat;
                            }),
              1);
}

TEST(Integrity, AnOptionalMatIsNeverRequired) {
    const Course course = testing::small_course();
    EXPECT_FALSE(mat_required(course, runner(1, 101), 1));
    EXPECT_TRUE(mat_required(course, runner(1, 101), 2));
    EXPECT_FALSE(mat_required(course, runner(1, 101), 99));
}

TEST(Integrity, ARelayRunnerOnlyHasToCrossTheirOwnLegsMats) {
    const Course course = testing::small_course();
    Entrant entrant = runner(1, 901, "RELAY");
    entrant.division = Division::Relay;
    entrant.leg = 2;
    EXPECT_FALSE(mat_required(course, entrant, 0));
    EXPECT_TRUE(mat_required(course, entrant, 1));
    EXPECT_TRUE(mat_required(course, entrant, 2));
    EXPECT_FALSE(mat_required(course, entrant, 3));
}

TEST(Integrity, RunningFasterThanAnyoneCanRunIsAFinding) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    // 5 km in four minutes: a car, a bike, or a chip in somebody's pocket.
    const Result result = make_result(
        course, {measured(1, at(0, 0)), measured(3, at(4, 0)), measured(4, at(30, 0))}, entrant);
    const std::vector<Finding> findings = audit(course, entrant, result, {});
    EXPECT_TRUE(has(findings, ReviewFlag::ImpossiblePace));
    EXPECT_TRUE(result.has_flag(ReviewFlag::ImpossiblePace));
}

TEST(Integrity, FastestSegmentSpeedIgnoresEstimatedSplits) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    const Result result = make_result(
        course, {measured(1, at(0, 0)), measured(3, at(25, 0)), measured(4, at(50, 0))}, entrant);
    const double speed = fastest_segment_speed(course, result);
    EXPECT_NEAR(speed, 5000.0 / (25.0 * 60.0), 0.01);
}

TEST(Integrity, SpeedIsZeroWithoutTwoMeasuredSplits) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    const Result result = make_result(course, {measured(1, at(0, 0))}, entrant);
    EXPECT_DOUBLE_EQ(fastest_segment_speed(course, result), 0.0);
}

TEST(Integrity, TimesThatGoBackwardsAreAFinding) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    Result result;
    result.tag = 1;
    result.bib = 101;
    result.splits = {measured(1, at(0, 0)), measured(2, at(13, 0)), measured(3, at(9, 0)),
                     measured(4, at(50, 0))};
    result.status = ResultStatus::Finished;
    const std::vector<Finding> findings = audit(course, entrant, result, {});
    EXPECT_TRUE(has(findings, ReviewFlag::TimesOutOfOrder));
}

TEST(Integrity, AFinishBeforeTheStartIsAFinding) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    Result result;
    result.tag = 1;
    result.bib = 101;
    result.splits = {measured(1, at(50, 0)), measured(2, at(13, 0)), measured(3, at(25, 0)),
                     measured(4, at(40, 0))};
    result.chip_time = -10 * kMillisPerMinute;
    result.status = ResultStatus::Finished;
    const std::vector<Finding> findings = audit(course, entrant, result, {});
    EXPECT_TRUE(has(findings, ReviewFlag::FinishBeforeStart));
}

TEST(Integrity, OneChipSeenTwiceAtSeveralMatsLooksCloned) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    const Result result = make_result(
        course,
        {measured(1, at(0, 0), 8), measured(1, at(31, 0), 8), measured(2, at(13, 0), 8),
         measured(2, at(44, 0), 8), measured(3, at(25, 0), 8), measured(3, at(57, 0), 8),
         measured(4, at(50, 0), 8), measured(4, at(81, 0), 8)},
        entrant);
    EXPECT_TRUE(has(audit(course, entrant, result, {}), ReviewFlag::ClonedTag));
}

TEST(Integrity, OneStrayReadAtOneMatIsNotedWithoutHoldingTheResult) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    const Result result =
        make_result(course,
                    {measured(1, at(0, 0)), measured(2, at(13, 0)), measured(3, at(25, 0)),
                     measured(3, at(70, 0), 1), measured(4, at(50, 0))},
                    entrant);
    const std::vector<Finding> findings = audit(course, entrant, result, {});
    EXPECT_TRUE(has(findings, ReviewFlag::SurplusRead));
    EXPECT_FALSE(has(findings, ReviewFlag::ClonedTag));
    EXPECT_FALSE(holds_result(ReviewFlag::SurplusRead));
}

TEST(Integrity, ASegmentFarFasterThanTheirOwnRaceIsAFinding) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    // Even pace to 5K, then 5 km covered in a third of the time: believable on its own, not
    // beside the rest of this runner's race.
    const Result result = make_result(course,
                                      {measured(1, at(0, 0)), measured(2, at(13, 0)),
                                       measured(3, at(26, 0)), measured(4, at(42, 0))},
                                      entrant);
    const std::vector<Finding> findings = audit(course, entrant, result, {});
    EXPECT_TRUE(has(findings, ReviewFlag::PaceOutOfKeeping));
    EXPECT_FALSE(has(findings, ReviewFlag::ImpossiblePace));  // The pace itself is runnable.
}

TEST(Integrity, PaceRatiosNeedThreeSegmentsBeforeTheySaySomething) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    const Result result = make_result(
        course, {measured(1, at(0, 0)), measured(3, at(25, 0)), measured(4, at(50, 0))}, entrant);
    EXPECT_TRUE(segment_speed_ratios(course, result).empty());
}

TEST(Integrity, TwoCrossingsWithinMinutesAreNotTreatedAsACloneAtAll) {  // NOLINT
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    // Two minutes apart: a runner who stepped back over the mat, not a second chip.
    const Result result =
        make_result(course,
                    {measured(1, at(0, 0)), measured(2, at(13, 0)), measured(3, at(25, 0)),
                     measured(3, at(27, 0)), measured(4, at(50, 0))},
                    entrant);
    EXPECT_FALSE(has(audit(course, entrant, result, {}), ReviewFlag::ClonedTag));
}

TEST(Integrity, AMatWhoseClockWasRejectedHoldsEveryResultThroughIt) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    const Result clean = make_result(course,
                                     {measured(1, at(0, 0)), measured(2, at(13, 0)),
                                      measured(3, at(25, 0)), measured(4, at(50, 0))},
                                     entrant);
    EXPECT_TRUE(has(audit(course, entrant, clean, {3}), ReviewFlag::UntrustedMatClock));
    EXPECT_FALSE(has(audit(course, entrant, clean, {}), ReviewFlag::UntrustedMatClock));
}

TEST(Integrity, ANonStarterIsNotACaseToAnswer) {
    const Course course = testing::small_course();
    const Entrant entrant = runner(1, 101);
    Result result;
    result.tag = 1;
    result.bib = 101;
    result.splits = {
        Split{1, 0, SplitSource::Missing, 0, 0}, Split{2, 0, SplitSource::Missing, 0, 0},
        Split{3, 0, SplitSource::Missing, 0, 0}, Split{4, 0, SplitSource::Missing, 0, 0}};
    result.status = ResultStatus::DidNotStart;
    EXPECT_TRUE(audit(course, entrant, result, {}).empty());
}

TEST(Integrity, FlagsAreCountedMostCommonFirst) {
    const std::vector<Finding> findings{
        Finding{1, 1, ReviewFlag::ImpossiblePace, ""}, Finding{2, 2, ReviewFlag::ClonedTag, ""},
        Finding{3, 3, ReviewFlag::ClonedTag, ""}, Finding{4, 4, ReviewFlag::ClonedTag, ""}};
    const auto counts = flag_counts(findings);
    ASSERT_EQ(counts.size(), 2U);
    EXPECT_EQ(counts[0].first, ReviewFlag::ClonedTag);
    EXPECT_EQ(counts[0].second, 3U);
    EXPECT_EQ(counts[1].second, 1U);
}

TEST(Integrity, AuditingAWholeFieldFindsTheSameThingsAsOneByOne) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101), runner(2, 102)};
    const ResultBuilder builder(course, entrants);
    std::unordered_map<TagId, std::vector<Split>> crossings;
    crossings[1] = {measured(1, at(0, 0)), measured(2, at(13, 0)), measured(3, at(25, 0)),
                    measured(4, at(50, 0))};
    crossings[2] = {measured(1, at(0, 0)), measured(3, at(4, 0)), measured(4, at(30, 0))};
    const auto results = builder.build(crossings);

    const std::vector<Finding> findings = audit_all(course, entrants, results, {});
    EXPECT_TRUE(has(findings, ReviewFlag::ImpossiblePace));
    for (const Finding& finding : findings) {
        EXPECT_EQ(finding.bib, 102U);  // Only the second runner has a case to answer.
        EXPECT_FALSE(finding.detail.empty());
    }
}

}  // namespace
}  // namespace rt
