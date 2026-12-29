#include "rt/results.hpp"

#include <gtest/gtest.h>

#include <cstdint>
#include <unordered_map>
#include <vector>

#include "fixtures.hpp"

namespace rt {
namespace {

using testing::at;
using testing::measured;
using testing::runner;

std::unordered_map<TagId, std::vector<Split>> crossings_of(TagId tag, std::vector<Split> splits) {
    std::unordered_map<TagId, std::vector<Split>> map;
    map[tag] = std::move(splits);
    return map;
}

TEST(Results, BuildsSplitsInCourseOrderWithChipAndGunTimes) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    const auto results =
        builder.build(crossings_of(1, {measured(1, at(2, 30)), measured(2, at(14, 0)),
                                       measured(3, at(25, 0)), measured(4, at(50, 0))}));

    ASSERT_EQ(results.size(), 1U);
    const Result& result = results[0];
    EXPECT_EQ(result.status, ResultStatus::Finished);
    EXPECT_EQ(result.splits.size(), 4U);
    EXPECT_EQ(result.chip_time, 47 * kMillisPerMinute + 30 * kMillisPerSecond);
    EXPECT_EQ(result.gun_time, 50 * kMillisPerMinute);
    EXPECT_FALSE(result.provisional);
    EXPECT_TRUE(result.official());
}

TEST(Results, EntrantsWithNoReadsDidNotStart) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    const auto results = builder.build({});
    ASSERT_EQ(results.size(), 1U);
    EXPECT_EQ(results[0].status, ResultStatus::DidNotStart);
    EXPECT_TRUE(results[0].flags.empty());
}

TEST(Results, StartedButNeverFinishedIsADidNotFinish) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    const auto results =
        builder.build(crossings_of(1, {measured(1, at(1, 0)), measured(3, at(26, 0))}));
    EXPECT_EQ(results[0].status, ResultStatus::DidNotFinish);
    EXPECT_EQ(results[0].chip_time, 0);
}

TEST(Results, FinishingAfterTheCutOffIsNotAFinish) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    const auto results =
        builder.build(crossings_of(1, {measured(1, at(1, 0)), measured(2, at(40, 0)),
                                       measured(3, at(80, 0)), measured(4, at(130, 0))}));
    EXPECT_EQ(results[0].status, ResultStatus::DidNotFinish);
}

TEST(Results, AMissingMiddleSplitIsInterpolatedOnDistance) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    // Seen at the start and at 5K, missed at 2.5K: halfway in distance, so halfway in time.
    const auto results = builder.build(
        crossings_of(1, {measured(1, at(0, 0)), measured(3, at(25, 0)), measured(4, at(50, 0))}));

    const Split* split = results[0].split(2);
    ASSERT_NE(split, nullptr);
    EXPECT_EQ(split->source, SplitSource::Estimated);
    EXPECT_EQ(split->time_of_day, at(12, 30));
    EXPECT_TRUE(results[0].provisional);
    EXPECT_FALSE(results[0].official());  // Marked, so a reader knows not to trust the split.
}

TEST(Results, AMissingSplitIsLeftAloneWhenTheBuilderIsToldNotToEstimate) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    JudgingPolicy policy;
    policy.estimate_missing_splits = false;
    const ResultBuilder builder(course, entrants, policy);
    const auto results = builder.build(
        crossings_of(1, {measured(1, at(0, 0)), measured(3, at(25, 0)), measured(4, at(50, 0))}));
    EXPECT_EQ(results[0].split(2)->source, SplitSource::Missing);
    EXPECT_FALSE(results[0].provisional);
}

TEST(Results, AMissedStartFallsBackToGunTimeAndIsMarkedProvisional) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    const auto results = builder.build(
        crossings_of(1, {measured(2, at(13, 0)), measured(3, at(25, 0)), measured(4, at(50, 0))}));
    EXPECT_EQ(results[0].chip_time, results[0].gun_time);
    EXPECT_EQ(results[0].chip_time, 50 * kMillisPerMinute);
    EXPECT_TRUE(results[0].provisional);
    // Missing the start is covered by gun time, so it is not held as a case to answer.
    EXPECT_FALSE(results[0].has_flag(ReviewFlag::MissedMandatoryMat));
    EXPECT_EQ(results[0].status, ResultStatus::Finished);
}

TEST(Results, AProvisionalTimeCanBeHeldBackInsteadOfPublished) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    JudgingPolicy policy;
    policy.publish_provisional = false;
    const ResultBuilder builder(course, entrants, policy);
    const auto results = builder.build(
        crossings_of(1, {measured(1, at(0, 0)), measured(3, at(25, 0)), measured(4, at(50, 0))}));
    EXPECT_EQ(results[0].status, ResultStatus::UnderReview);
}

TEST(Results, ASecondCrossingOfOneMatIsNotedButDoesNotHoldTheResult) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    const auto results = builder.build(
        crossings_of(1, {measured(1, at(0, 0)), measured(2, at(13, 0)), measured(3, at(25, 0)),
                         measured(3, at(57, 0)), measured(4, at(50, 0))}));
    ASSERT_EQ(results[0].duplicates.size(), 1U);
    EXPECT_EQ(results[0].duplicates[0].mat, 3);
    EXPECT_TRUE(results[0].has_flag(ReviewFlag::SurplusRead));
    EXPECT_FALSE(results[0].has_flag(ReviewFlag::ClonedTag));
    EXPECT_EQ(results[0].status, ResultStatus::Finished);
    EXPECT_TRUE(results[0].official());
}

TEST(Results, ASecondSetOfCrossingsAtSeveralMatsHoldsTheResult) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101)};
    const ResultBuilder builder(course, entrants);
    // The same number on the course twice, half an hour apart at every mat.
    const auto results = builder.build(crossings_of(
        1, {measured(1, at(0, 0), 8), measured(1, at(30, 0), 8), measured(3, at(25, 0), 8),
            measured(3, at(55, 0), 8), measured(4, at(50, 0), 8), measured(4, at(80, 0), 8)}));
    EXPECT_TRUE(results[0].has_flag(ReviewFlag::ClonedTag));
    EXPECT_EQ(results[0].status, ResultStatus::UnderReview);
    EXPECT_FALSE(results[0].official());
}

TEST(Results, ResultsComeBackInBibOrder) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(7, 300), runner(8, 100), runner(9, 200)};
    const ResultBuilder builder(course, entrants);
    const auto results = builder.build({});
    ASSERT_EQ(results.size(), 3U);
    EXPECT_EQ(results[0].bib, 100U);
    EXPECT_EQ(results[1].bib, 200U);
    EXPECT_EQ(results[2].bib, 300U);
}

TEST(Results, ARelayRunnerIsTimedOverTheirOwnLeg) {
    const Course course = testing::small_course();
    Entrant leg_two = runner(2, 902, "RELAY", "Test AC Relay");
    leg_two.division = Division::Relay;
    leg_two.team = 1;
    leg_two.leg = 2;
    const std::vector<Entrant> entrants{leg_two};
    const ResultBuilder builder(course, entrants);
    const auto results =
        builder.build(crossings_of(2, {measured(2, at(14, 0)), measured(3, at(26, 0))}));

    EXPECT_EQ(results[0].status, ResultStatus::Finished);
    EXPECT_EQ(results[0].chip_time, 12 * kMillisPerMinute);
    // The start and finish lines belong to team-mates, so missing them is not a finding.
    EXPECT_TRUE(results[0].flags.empty());
}

TEST(Results, RelayTeamsAreJoinedAndEarlyHandoversAreSeen) {
    Course course = testing::small_course();
    std::vector<Entrant> entrants;
    for (std::uint8_t leg = 1; leg <= 3; ++leg) {
        Entrant entrant = runner(10 + leg, 900U + leg, "RELAY", "Test AC Relay");
        entrant.division = Division::Relay;
        entrant.team = 1;
        entrant.leg = leg;
        entrants.push_back(entrant);
    }
    const ResultBuilder builder(course, entrants);
    std::unordered_map<TagId, std::vector<Split>> crossings;
    crossings[11] = {measured(1, at(0, 0)), measured(2, at(12, 0))};
    crossings[12] = {measured(2, at(12, 0)), measured(3, at(25, 0))};
    // Leg three set off two minutes before leg two arrived.
    crossings[13] = {measured(3, at(23, 0)), measured(4, at(48, 0))};
    const auto results = builder.build(crossings);

    const auto teams = builder.relay_teams(results);
    ASSERT_EQ(teams.size(), 1U);
    EXPECT_TRUE(teams[0].complete);
    EXPECT_EQ(teams[0].legs_completed, 3);
    EXPECT_EQ(teams[0].elapsed, 48 * kMillisPerMinute);
    EXPECT_TRUE(teams[0].overlapping_legs);
}

TEST(Results, SummaryCountsEveryOutcome) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{runner(1, 101), runner(2, 102), runner(3, 103)};
    const ResultBuilder builder(course, entrants);
    std::unordered_map<TagId, std::vector<Split>> crossings;
    crossings[1] = {measured(1, at(0, 0)), measured(2, at(13, 0)), measured(3, at(25, 0)),
                    measured(4, at(50, 0))};
    crossings[2] = {measured(1, at(0, 0)), measured(3, at(25, 0))};
    const auto results = builder.build(crossings);

    const ResultTotals totals = summarise(results);
    EXPECT_EQ(totals.finished, 1U);
    EXPECT_EQ(totals.did_not_finish, 1U);
    EXPECT_EQ(totals.did_not_start, 1U);
    EXPECT_EQ(totals.estimated_splits, 1U);  // 2.5K filled in for the runner who stopped.
}

}  // namespace
}  // namespace rt
