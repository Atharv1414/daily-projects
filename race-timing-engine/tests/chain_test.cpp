#include "rt/chain.hpp"

#include <gtest/gtest.h>

#include <vector>

#include "fixtures.hpp"

namespace rt {
namespace {

using testing::at;
using testing::measured;

std::vector<std::vector<Split>> candidates_of(std::vector<std::vector<Split>> mats) { return mats; }

TEST(Chain, TakesTheOnlyCrossingAtEachMat) {
    const Course course = testing::small_course();
    const Chain chain = choose_chain(course, candidates_of({{measured(1, at(0, 0))},
                                                            {measured(2, at(13, 0))},
                                                            {measured(3, at(25, 0))},
                                                            {measured(4, at(50, 0))}}));
    EXPECT_EQ(chain.used, 4U);
    EXPECT_EQ(chain.implausible, 0U);
    EXPECT_EQ(chain.span, 50 * kMillisPerMinute);
    EXPECT_EQ(chain.chosen, (std::vector<int>{0, 0, 0, 0}));
}

TEST(Chain, SkipsAMatWithNoCrossing) {
    const Course course = testing::small_course();
    const Chain chain = choose_chain(
        course,
        candidates_of(
            {{measured(1, at(0, 0))}, {}, {measured(3, at(25, 0))}, {measured(4, at(50, 0))}}));
    EXPECT_EQ(chain.used, 3U);
    EXPECT_EQ(chain.chosen[1], -1);
}

TEST(Chain, WithNothingAtAllChoosesNothing) {
    const Course course = testing::small_course();
    const Chain chain = choose_chain(course, candidates_of({{}, {}, {}, {}}));
    EXPECT_EQ(chain.used, 0U);
    EXPECT_EQ(chain.span, 0);
}

TEST(Chain, DropsACrossingThatWouldSendTheRunnerBackwards) {
    const Course course = testing::small_course();
    // A single crossing at 5K, hours before the start: a chip read in the race village.
    const Chain chain = choose_chain(course, candidates_of({{measured(1, at(10, 0))},
                                                            {measured(2, at(-5, 0))},
                                                            {measured(3, at(35, 0))},
                                                            {measured(4, at(60, 0))}}));
    EXPECT_EQ(chain.used, 3U);
    EXPECT_EQ(chain.chosen[1], -1);
}

TEST(Chain, PrefersTheWellReadCrossingOverASingleStrayRead) {
    const Course course = testing::small_course();
    // Two crossings at the start: one read once (a chip in a bag), one read nine times.
    std::vector<Split> start{measured(1, at(6, 0), 1), measured(1, at(1, 0), 9)};
    const Chain chain = choose_chain(
        course,
        candidates_of(
            {start, {measured(2, at(14, 0))}, {measured(3, at(26, 0))}, {measured(4, at(52, 0))}}));
    ASSERT_EQ(chain.used, 4U);
    EXPECT_EQ(chain.chosen[0], 1);  // The one with nine reads, even though it is not the tightest.
}

TEST(Chain, PrefersMoreTimingPointsOverATighterChain) {
    const Course course = testing::small_course();
    // Choosing the later start would lose the 5K crossing, which comes before it.
    std::vector<Split> start{measured(1, at(0, 0), 4), measured(1, at(20, 0), 9)};
    const Chain chain = choose_chain(
        course,
        candidates_of(
            {start, {measured(2, at(13, 0))}, {measured(3, at(25, 0))}, {measured(4, at(50, 0))}}));
    EXPECT_EQ(chain.used, 4U);
    EXPECT_EQ(chain.chosen[0], 0);
}

TEST(Chain, KeepsAnImpossibleSegmentWhenThereIsNoAlternative) {
    const Course course = testing::small_course();
    // 5 km in three minutes. The chain has to contain it, and hiding it would hide the cheat.
    const Chain chain = choose_chain(
        course,
        candidates_of(
            {{measured(1, at(0, 0))}, {}, {measured(3, at(3, 0))}, {measured(4, at(30, 0))}}));
    EXPECT_EQ(chain.used, 3U);
    EXPECT_EQ(chain.implausible, 1U);
}

TEST(Chain, AvoidsAnImpossibleSegmentWhenAnotherCrossingFits) {
    const Course course = testing::small_course();
    std::vector<Split> five_k{measured(3, at(3, 0), 5), measured(3, at(28, 0), 5)};
    const Chain chain = choose_chain(
        course,
        candidates_of(
            {{measured(1, at(0, 0))}, {measured(2, at(14, 0))}, five_k, {measured(4, at(55, 0))}}));
    EXPECT_EQ(chain.used, 4U);
    EXPECT_EQ(chain.implausible, 0U);
    EXPECT_EQ(chain.chosen[2], 1);
}

TEST(Chain, SeparatesAClonedChipsRaceFromTheOwners) {
    const Course course = testing::small_course();
    // Every mat read twice, thirty minutes apart: two runners wearing the same number.
    const Chain chain = choose_chain(
        course, candidates_of({{measured(1, at(0, 0), 6), measured(1, at(30, 0), 6)},
                               {measured(2, at(13, 0), 6), measured(2, at(43, 0), 6)},
                               {measured(3, at(25, 0), 6), measured(3, at(55, 0), 6)},
                               {measured(4, at(50, 0), 6), measured(4, at(80, 0), 6)}}));
    EXPECT_EQ(chain.used, 4U);
    // One race or the other, not a mixture of the two.
    EXPECT_TRUE(chain.chosen == (std::vector<int>{0, 0, 0, 0}) ||
                chain.chosen == (std::vector<int>{1, 1, 1, 1}));
}

TEST(Chain, HandlesMoreCandidatesThanItWillConsiderWithoutFalling) {
    const Course course = testing::small_course();
    std::vector<Split> noisy;
    for (int index = 0; index < 20; ++index) {
        noisy.push_back(measured(2, at(10 + index, 0), 2));
    }
    const Chain chain = choose_chain(
        course,
        candidates_of(
            {{measured(1, at(0, 0))}, noisy, {measured(3, at(40, 0))}, {measured(4, at(60, 0))}}));
    EXPECT_EQ(chain.used, 4U);
    EXPECT_GE(chain.chosen[1], 0);
}

TEST(Chain, RefusesCandidatesThatDoNotMatchTheCourse) {
    const Course course = testing::small_course();
    const Chain chain = choose_chain(course, candidates_of({{measured(1, at(0, 0))}}));
    EXPECT_EQ(chain.used, 0U);
}

}  // namespace
}  // namespace rt
