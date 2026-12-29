#include "rt/leaderboard.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cstddef>
#include <vector>

#include "fixtures.hpp"

namespace rt {
namespace {

using testing::runner;

Result finisher(TagId tag, BibNumber bib, Millis chip_time) {
    Result result;
    result.tag = tag;
    result.bib = bib;
    result.status = ResultStatus::Finished;
    result.chip_time = chip_time;
    result.gun_time = chip_time + 30 * kMillisPerSecond;
    return result;
}

TEST(RankIndex, CountsNobodyAheadOfTheFirstTime) {
    RankIndex index;
    index.add(30 * kMillisPerMinute);
    EXPECT_EQ(index.place(30 * kMillisPerMinute), 1U);
    EXPECT_EQ(index.size(), 1U);
}

TEST(RankIndex, PlacesByHowManyAreFaster) {
    RankIndex index;
    index.add(30 * kMillisPerMinute);
    index.add(40 * kMillisPerMinute);
    index.add(50 * kMillisPerMinute);
    EXPECT_EQ(index.place(30 * kMillisPerMinute), 1U);
    EXPECT_EQ(index.place(40 * kMillisPerMinute), 2U);
    EXPECT_EQ(index.place(50 * kMillisPerMinute), 3U);
    EXPECT_EQ(index.place(45 * kMillisPerMinute), 3U);  // Where a time would land.
}

TEST(RankIndex, TiedTimesShareTheBetterPlace) {
    RankIndex index;
    index.add(30 * kMillisPerMinute);
    index.add(30 * kMillisPerMinute);
    index.add(31 * kMillisPerMinute);
    EXPECT_EQ(index.place(30 * kMillisPerMinute), 1U);
    EXPECT_EQ(index.place(31 * kMillisPerMinute), 3U);
}

TEST(RankIndex, AgreesWithCountingByHandOverAWholeField) {
    RankIndex index;
    std::vector<Millis> times;
    for (int runner_index = 0; runner_index < 2000; ++runner_index) {
        const Millis time = 60 * kMillisPerMinute + (runner_index * 37 % 4800) * kMillisPerSecond;
        times.push_back(time);
        index.add(time);
    }
    for (const Millis time : {times[0], times[500], times[1999]}) {
        const auto faster = static_cast<std::size_t>(std::count_if(
            times.begin(), times.end(), [time](Millis other) { return other < time; }));
        EXPECT_EQ(index.ahead_of(time), faster);
    }
}

TEST(RankIndex, GivesTheTimeAtAPlace) {
    RankIndex index;
    index.add(30 * kMillisPerMinute);
    index.add(40 * kMillisPerMinute);
    index.add(50 * kMillisPerMinute);
    EXPECT_EQ(index.time_at_place(1), 30 * kMillisPerMinute);
    EXPECT_EQ(index.time_at_place(3), 50 * kMillisPerMinute);
    EXPECT_EQ(index.time_at_place(4), -1);
    EXPECT_EQ(index.time_at_place(0), -1);
}

TEST(RankIndex, TimesPastTheSpanLandInTheLastBucketRatherThanCrash) {
    RankIndex index(1 * kMillisPerHour, 100);
    index.add(5 * kMillisPerHour);
    index.add(30 * kMillisPerMinute);
    EXPECT_EQ(index.size(), 2U);
    EXPECT_EQ(index.place(30 * kMillisPerMinute), 1U);
}

TEST(Leaderboard, HandsOutPlacesAsRunnersFinish) {
    Leaderboard board;
    const auto first = board.add(runner(1, 101), finisher(1, 101, 70 * kMillisPerMinute));
    const auto second = board.add(runner(2, 102), finisher(2, 102, 75 * kMillisPerMinute));
    EXPECT_EQ(first.overall, 1U);
    EXPECT_EQ(second.overall, 2U);
    EXPECT_EQ(board.finishers(), 2U);
}

TEST(Leaderboard, CategoryPlacesAreCountedSeparately) {
    Leaderboard board;
    board.add(runner(1, 101, "SM"), finisher(1, 101, 70 * kMillisPerMinute));
    const auto veteran = board.add(runner(2, 102, "V40M"), finisher(2, 102, 72 * kMillisPerMinute));
    EXPECT_EQ(veteran.overall, 2U);
    EXPECT_EQ(veteran.in_category, 1U);  // First in their age group despite being second overall.
}

TEST(Leaderboard, StandingsAreOrderedAndNumbered) {
    Leaderboard board;
    board.add(runner(3, 103, "SM"), finisher(3, 103, 80 * kMillisPerMinute));
    board.add(runner(1, 101, "SM"), finisher(1, 101, 70 * kMillisPerMinute));
    board.add(runner(2, 102, "V40M"), finisher(2, 102, 75 * kMillisPerMinute));

    const auto standings = board.standings();
    ASSERT_EQ(standings.size(), 3U);
    EXPECT_EQ(standings[0].bib, 101U);
    EXPECT_EQ(standings[1].bib, 102U);
    EXPECT_EQ(standings[2].overall, 3U);
    EXPECT_EQ(standings[2].in_category, 2U);
}

TEST(Leaderboard, StandingsCanBeNarrowedToOneCategory) {
    Leaderboard board;
    board.add(runner(1, 101, "SM"), finisher(1, 101, 70 * kMillisPerMinute));
    board.add(runner(2, 102, "V40M"), finisher(2, 102, 75 * kMillisPerMinute));
    board.add(runner(3, 103, "V40M"), finisher(3, 103, 85 * kMillisPerMinute));

    const auto veterans = board.standings("V40M");
    ASSERT_EQ(veterans.size(), 2U);
    EXPECT_EQ(veterans[0].bib, 102U);
    EXPECT_EQ(veterans[1].in_category, 2U);
}

TEST(Leaderboard, ProvisionalTimesAreCarriedThrough) {
    Leaderboard board;
    Result result = finisher(1, 101, 70 * kMillisPerMinute);
    result.provisional = true;
    EXPECT_TRUE(board.add(runner(1, 101), result).provisional);
}

TEST(Leaderboard, ClubTeamsScoreTheirFirstThreePlaces) {
    Leaderboard board(3);
    board.add(runner(1, 101, "SM", "Pennine"), finisher(1, 101, 70 * kMillisPerMinute));
    board.add(runner(2, 102, "SM", "Calder"), finisher(2, 102, 71 * kMillisPerMinute));
    board.add(runner(3, 103, "SM", "Pennine"), finisher(3, 103, 72 * kMillisPerMinute));
    board.add(runner(4, 104, "SM", "Pennine"), finisher(4, 104, 73 * kMillisPerMinute));
    board.add(runner(5, 105, "SM", "Pennine"), finisher(5, 105, 74 * kMillisPerMinute));

    const auto scores = board.team_scores();
    ASSERT_EQ(scores.size(), 2U);
    EXPECT_EQ(scores[0].club, "Pennine");
    EXPECT_TRUE(scores[0].complete);
    EXPECT_EQ(scores[0].points, 1U + 3U + 4U);  // The fourth runner does not score.
    EXPECT_EQ(scores[0].places.size(), 3U);
    EXPECT_FALSE(scores[1].complete);  // Calder had one runner: no team.
}

TEST(Leaderboard, UnattachedRunnersScoreForNobody) {
    Leaderboard board(2);
    board.add(runner(1, 101, "SM", ""), finisher(1, 101, 70 * kMillisPerMinute));
    board.add(runner(2, 102, "SM", "Calder"), finisher(2, 102, 71 * kMillisPerMinute));
    board.add(runner(3, 103, "SM", "Calder"), finisher(3, 103, 72 * kMillisPerMinute));
    const auto scores = board.team_scores();
    ASSERT_EQ(scores.size(), 1U);
    EXPECT_EQ(scores[0].club, "Calder");
    EXPECT_EQ(scores[0].points, 2U + 3U);
}

}  // namespace
}  // namespace rt
