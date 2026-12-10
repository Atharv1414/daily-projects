#include "bmm/matcher.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>

#include "bmm/evaluation.hpp"
#include "test_util.hpp"

namespace bmm {
namespace {

TEST(PoissonTail, AgreesWithDirectSummation) {
    for (const double mean : {0.2, 1.0, 4.0}) {
        for (const std::uint32_t k : {8U, 12U, 20U}) {
            double tail = 0.0;
            for (std::uint32_t i = k; i < k + 60; ++i) {
                tail += std::exp(i * std::log(mean) - mean - std::lgamma(i + 1.0));
            }
            EXPECT_NEAR(log10_poisson_tail(k, mean), std::log10(tail), 0.05);
        }
    }
    EXPECT_EQ(log10_poisson_tail(0, 2.0), 0.0);
    EXPECT_EQ(log10_poisson_tail(2, 5.0), 0.0);
    EXPECT_LT(log10_poisson_tail(5, 0.0), -300.0);
}

TEST(SpeedGrid, StartsAtNormalAndAlternates) {
    const auto grid = speed_grid(0.01);
    ASSERT_EQ(grid.size(), 5U);
    EXPECT_DOUBLE_EQ(grid[0], 1.0);
    EXPECT_DOUBLE_EQ(grid[1], 1.005);
    EXPECT_DOUBLE_EQ(grid[2], 0.995);
    EXPECT_DOUBLE_EQ(grid[4], 0.99);
}

class EveryTrack : public testing::TestWithParam<std::size_t> {};

TEST_P(EveryTrack, IsFoundAtTheRightPlace) {
    const auto& lib = test::Library::get();
    const double start = 4.0 + static_cast<double>(GetParam());
    const Matcher matcher(lib.index);
    const auto found = matcher.identify(test::cut(lib.audio[GetParam()], start, 8));
    ASSERT_EQ(found.size(), 1U);
    EXPECT_EQ(found[0].track, GetParam());
    EXPECT_NEAR(frames_to_seconds(found[0].position), start, 0.1);
}
INSTANTIATE_TEST_SUITE_P(Catalogue, EveryTrack, testing::Range<std::size_t>(0, 12));

TEST(Matcher, TellsARerecordingFromTheOriginal) {
    const auto& lib = test::Library::get();
    std::size_t pairs = 0;
    for (std::size_t i = 0; i < lib.specs.size(); ++i) {
        for (std::size_t j = 0; j < i; ++j) {
            if (lib.specs[i].composition != lib.specs[j].composition) continue;
            ++pairs;
            const Matcher matcher(lib.index);
            EXPECT_EQ(matcher.identify(test::cut(lib.audio[i], 10, 8)).at(0).track, i);
            EXPECT_EQ(matcher.identify(test::cut(lib.audio[j], 10, 8)).at(0).track, j);
        }
    }
    EXPECT_GT(pairs, 0U) << "the test catalogue should contain a re-recording";
}

struct Damage {
    const char* name;
    Condition condition;
};
class Damaged : public testing::TestWithParam<Damage> {};

TEST_P(Damaged, ClipIsStillRecognised) {
    const auto& lib = test::Library::get();
    MatchConfig config;
    config.speeds = speed_grid(0.04);
    const Matcher matcher(lib.index, config);
    for (const std::size_t track : {0U, 5U, 9U}) {
        const auto clip = degraded_clip(lib.audio[track], 6.0, GetParam().condition, 21 + track);
        const auto found = matcher.identify(clip);
        ASSERT_FALSE(found.empty()) << GetParam().name;
        EXPECT_EQ(found[0].track, track);
        EXPECT_NEAR(found[0].speed, GetParam().condition.speed, 0.006);
    }
}
INSTANTIATE_TEST_SUITE_P(Conditions, Damaged,
                         testing::Values(Damage{"noise", {"", 10, 8}},
                                         Damage{"voice", {"", 10, 1000, 3}},
                                         Damage{"processing", {"", 10, 1000, 1000, true}},
                                         Damage{"phone", {"", 10, 12, 1000, true, true}},
                                         Damage{"fast", {"", 10, 1000, 1000, false, false, 1.02}},
                                         Damage{"slow", {"", 10, 1000, 1000, false, false, 0.97}}),
                         [](const auto& param_info) { return std::string(param_info.param.name); });

TEST(Matcher, NormalSpeedSearchMissesAFastCopy) {
    const auto& lib = test::Library::get();
    const auto clip = degraded_clip(lib.audio[0], 6, {"", 10, 1000, 1000, false, false, 1.03}, 1);
    EXPECT_TRUE(Matcher(lib.index).identify(clip).empty());
}

TEST(Matcher, StaysSilentForMusicItDoesNotKnow) {
    const auto& lib = test::Library::get();
    MatchConfig config;
    config.speeds = speed_grid(0.04);
    const Matcher matcher(lib.index, config);
    for (const auto& spec : lib.outsiders) {
        EXPECT_TRUE(matcher.identify(test::cut(render_track(spec), 5, 10)).empty());
    }
    EXPECT_TRUE(matcher.identify(render_speech(4, 10)).empty());
    EXPECT_TRUE(matcher.identify({}).empty());
}

TEST(Matcher, OriginMovesThePositionNotTheAnswer) {
    const auto& lib = test::Library::get();
    auto marks = pair_peaks(find_peaks(test::cut(lib.audio[3], 10, 8)));
    const Matcher matcher(lib.index);
    const auto plain = matcher.match(marks);
    for (Landmark& m : marks) m.frame += 5000;
    const auto shifted = matcher.match(marks, 1, 5000);
    ASSERT_EQ(plain.size(), 1U);
    ASSERT_EQ(shifted.size(), 1U);
    EXPECT_DOUBLE_EQ(plain[0].position, shifted[0].position);
}

TEST(Matcher, SupportCoversTheMusicOnly) {
    const auto& lib = test::Library::get();
    Samples clip(seconds_to_samples(4), 0.0F);
    const auto music = test::cut(lib.audio[4], 8, 6);
    clip.insert(clip.end(), music.begin(), music.end());
    const auto marks = pair_peaks(find_peaks(clip));
    const Matcher matcher(lib.index);
    const auto found = matcher.match(marks);
    ASSERT_EQ(found.size(), 1U);
    const auto frames = matcher.supporting_frames(marks, found[0], 0);
    ASSERT_GT(frames.size(), 50U);
    EXPECT_GT(frames_to_seconds(frames.front()), 3.8);
    EXPECT_TRUE(std::ranges::is_sorted(frames));
}

TEST(Matcher, CommonHashesAreSkipped) {
    const auto& lib = test::Library::get();
    MatchConfig config;
    config.max_postings = 0;
    EXPECT_TRUE(Matcher(lib.index, config).identify(test::cut(lib.audio[0], 5, 8)).empty());
}

}  // namespace
}  // namespace bmm
