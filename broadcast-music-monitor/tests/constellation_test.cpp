#include "bmm/constellation.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <map>

#include "bmm/dsp.hpp"
#include "test_util.hpp"

namespace bmm {
namespace {

TEST(Peaks, FindsAToneBetweenTwoBins) {
    const double hz = 1003.0;  // bin 128.4
    const auto peaks = find_peaks(test::tone(hz, 2));
    ASSERT_FALSE(peaks.empty());
    const auto loudest = std::ranges::max_element(peaks, {}, &Peak::level);
    EXPECT_NEAR(static_cast<double>(loudest->bin), hz * kFrameSize / kSampleRate, 0.1);
}

TEST(Peaks, SilenceAndShortClipsGiveNone) {
    EXPECT_TRUE(find_peaks(Samples(seconds_to_samples(2), 0.0F)).empty());
    EXPECT_TRUE(find_peaks(test::tone(440, 0.1)).empty());
    EXPECT_TRUE(find_peaks({}).empty());
}

TEST(Peaks, DensityIsCapped) {
    Rng rng(1);
    Samples noise(seconds_to_samples(10));
    for (float& v : noise) v = static_cast<float>(rng.normal() * 0.2);
    std::map<std::uint32_t, std::size_t> per_block;
    for (const Peak& p : find_peaks(noise)) ++per_block[p.frame / 32];
    for (const auto& [block, count] : per_block) EXPECT_LE(count, PeakConfig{}.peaks_per_second);
}

TEST(Peaks, EachOneIsTheMaximumOfItsNeighbourhood) {
    const auto& lib = test::Library::get();
    const PeakConfig config;
    const auto peaks = find_peaks(test::cut(lib.audio[0], 0, 15));
    ASSERT_GT(peaks.size(), 200U);
    for (std::size_t i = 0; i < peaks.size(); ++i) {
        for (std::size_t j = i + 1; j < peaks.size(); ++j) {
            if (peaks[j].frame - peaks[i].frame > config.reach_frames) break;
            // Interpolation can move each peak by up to half a bin.
            EXPECT_GT(std::abs(peaks[j].bin - peaks[i].bin),
                      static_cast<float>(config.reach_bins) - 1.0F);
        }
    }
}

class ChunkSize : public testing::TestWithParam<std::size_t> {};

TEST_P(ChunkSize, DoesNotChangeThePeaks) {
    const auto& lib = test::Library::get();
    const auto clip = test::cut(lib.audio[1], 3, 6);
    ConstellationStream stream;
    std::vector<Peak> streamed;
    for (std::size_t at = 0; at < clip.size(); at += GetParam()) {
        stream.push(clip.subspan(at, std::min(GetParam(), clip.size() - at)), streamed);
    }
    stream.finish(streamed);
    EXPECT_EQ(streamed, find_peaks(clip));
}
INSTANTIATE_TEST_SUITE_P(Sizes, ChunkSize, testing::Values(1, 77, 256, 1024, 5000));

TEST(Peaks, SurviveAChangeOfVolume) {
    const auto& lib = test::Library::get();
    const auto clip = test::cut(lib.audio[2], 5, 8);
    Samples quiet(clip.begin(), clip.end());
    for (float& v : quiet) v *= 0.25F;
    const auto loud_peaks = find_peaks(clip);
    const auto quiet_peaks = find_peaks(quiet);
    ASSERT_EQ(loud_peaks.size(), quiet_peaks.size());
    for (std::size_t i = 0; i < loud_peaks.size(); ++i) {
        EXPECT_EQ(loud_peaks[i].frame, quiet_peaks[i].frame);
        EXPECT_NEAR(loud_peaks[i].bin, quiet_peaks[i].bin, 0.01F);
    }
}

TEST(Pairs, RespectFanOutGapAndDistance) {
    std::vector<Peak> peaks = {{0, 100, 1}, {0, 120, 1}, {10, 110, 1}, {20, 300, 1}, {100, 100, 1}};
    const auto marks = pair_peaks(peaks);
    ASSERT_EQ(marks.size(), 2U);  // both frame-0 peaks with the one at frame 10
    EXPECT_EQ(marks[0].gap, 10);
    EXPECT_FLOAT_EQ(marks[1].bin1, 120);

    peaks.clear();
    for (std::uint32_t f = 0; f < 20; ++f) peaks.push_back({f, 100, 1});
    EXPECT_EQ(pair_peaks(peaks, {.fan_out = 3}).size(), 17 * 3 + 2 + 1U);
}

TEST(Hash, PacksEveryFieldWithoutCollisions) {
    const auto base = landmark_hash({0, 100, 200, 30});
    EXPECT_LT(base, 1U << kHashBits);
    EXPECT_NE(base, landmark_hash({0, 101, 200, 30}));
    EXPECT_NE(base, landmark_hash({0, 100, 201, 30}));
    EXPECT_NE(base, landmark_hash({0, 100, 200, 31}));
    EXPECT_EQ(base, landmark_hash({999, 100, 200, 30})) << "time of day must not matter";
    EXPECT_EQ(landmark_hash({0, 511.6F, 200, 30}), kNoHash);
}

TEST(Hash, UndoesASpeedChange) {
    // The landmark (200, 240, 40) played 2% fast is heard at (204, 244.8) with a gap of 39.2.
    const Landmark heard{0, 204.0F, 244.8F, 39};
    EXPECT_EQ(landmark_hash(heard, 1.02), landmark_hash({0, 200, 240, 40}));
    EXPECT_NE(landmark_hash(heard, 1.0), landmark_hash({0, 200, 240, 40}));
}

}  // namespace
}  // namespace bmm
