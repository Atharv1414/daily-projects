#include "bmm/monitor.hpp"

#include <gtest/gtest.h>

#include <algorithm>

#include "bmm/dsp.hpp"
#include "test_util.hpp"

namespace bmm {
namespace {

void append(Samples& out, std::span<const float> more) {
    out.insert(out.end(), more.begin(), more.end());
}

std::vector<Play> monitor(const Samples& audio, std::size_t chunk = 100000) {
    const auto& lib = test::Library::get();
    const Matcher matcher(lib.index);
    StationMonitor watch(matcher);
    for (std::size_t at = 0; at < audio.size(); at += chunk) {
        watch.push(std::span(audio).subspan(at, std::min(chunk, audio.size() - at)));
    }
    return watch.finish();
}

TEST(Monitor, LogsSongsBetweenSpeech) {
    const auto& lib = test::Library::get();
    Samples air = render_speech(1, 10);
    append(air, test::cut(lib.audio[2], 0, 25));
    append(air, render_speech(2, 20));
    append(air, test::cut(lib.audio[7], 5, 20));
    const auto log = monitor(air);
    ASSERT_EQ(log.size(), 2U);
    EXPECT_EQ(log[0].track, 2U);
    EXPECT_NEAR(log[0].start, 10, 1.0);
    EXPECT_NEAR(log[0].end, 35, 2.0);
    EXPECT_NEAR(log[0].track_position, log[0].start - 10, 0.2);
    EXPECT_EQ(log[1].track, 7U);
    EXPECT_NEAR(log[1].start, 55, 1.0);
    EXPECT_NEAR(log[1].track_position, 5 + log[1].start - 55, 0.2);
}

TEST(Monitor, ChunkSizeDoesNotChangeTheLog) {
    const auto& lib = test::Library::get();
    Samples air(test::cut(lib.audio[1], 0, 20).begin(), test::cut(lib.audio[1], 0, 20).end());
    append(air, test::cut(lib.audio[6], 0, 20));
    const auto a = monitor(air, 999);
    const auto b = monitor(air, air.size());
    ASSERT_EQ(a.size(), 2U);
    ASSERT_EQ(b.size(), 2U);
    for (std::size_t i = 0; i < a.size(); ++i) {
        EXPECT_EQ(a[i].track, b[i].track);
        EXPECT_DOUBLE_EQ(a[i].start, b[i].start);
        EXPECT_DOUBLE_EQ(a[i].end, b[i].end);
        EXPECT_EQ(a[i].votes, b[i].votes);
    }
}

TEST(Monitor, TalkingOverTheMiddleDoesNotSplitAPlay) {
    const auto& lib = test::Library::get();
    Samples air = lib.audio[5];
    const Samples voice = render_speech(9, 7);
    for (std::size_t i = 0; i < voice.size(); ++i) {
        float& s = air[seconds_to_samples(12) + i];
        s = 0.02F * s + voice[i];  // music ducked right down
    }
    const auto log = monitor(air);
    ASSERT_EQ(log.size(), 1U);
    EXPECT_GT(log[0].seconds(), lib.specs[5].seconds - 4);
}

TEST(Monitor, TheSameSongTwiceIsTwoPlays) {
    const auto& lib = test::Library::get();
    Samples air(test::cut(lib.audio[8], 0, 20).begin(), test::cut(lib.audio[8], 0, 20).end());
    append(air, test::cut(lib.audio[8], 0, 20));
    const auto log = monitor(air);
    ASSERT_EQ(log.size(), 2U);
    EXPECT_EQ(log[0].track, 8U);
    EXPECT_EQ(log[1].track, 8U);
    EXPECT_NEAR(log[1].start, 20, 1.5);
}

TEST(Monitor, SilenceAndUnknownMusicGiveAnEmptyLog) {
    EXPECT_TRUE(monitor(Samples(seconds_to_samples(20), 0.0F)).empty());
    EXPECT_TRUE(monitor(render_track(test::Library::get().outsiders[0])).empty());
    EXPECT_TRUE(monitor({}).empty());
}

TEST(Overlaps, AStrongerPlayExplainsAWeakerOne) {
    const Play strong{1, 0, 100, 0, 1, 90, 5000};
    const Play inside{2, 40, 50, 0, 1, 60, 60};
    const Play crossfade{3, 96, 200, 0, 1, 90, 4000};
    const auto kept = resolve_overlaps({inside, crossfade, strong});
    ASSERT_EQ(kept.size(), 2U);
    EXPECT_EQ(kept[0].track, 1U);
    EXPECT_EQ(kept[1].track, 3U);
}

TEST(Quality, CountsMissedWrongAndRepeatedEntries) {
    const std::vector<TruePlay> truth = {
        {1, 0, 100, 0}, {2, 100, 200, 0}, {std::nullopt, 200, 300, 0}, {3, 300, 303, 0}};
    const std::vector<Play> log = {
        {1, 2, 99, 0, 1, 0, 0}, {1, 3, 98, 0, 1, 0, 0}, {5, 210, 240, 0, 1, 0, 0}};
    const auto q = compare_with_truth(log, truth);
    EXPECT_EQ(q.true_plays, 2U);  // unknown music and a three-second burst do not count
    EXPECT_EQ(q.correct, 1U);
    EXPECT_DOUBLE_EQ(q.recall(), 0.5);
    EXPECT_DOUBLE_EQ(q.precision(), 1.0 / 3.0);
    EXPECT_DOUBLE_EQ(q.median_start_error, 2.0);
}

TEST(Monitor, MarksAWholeProgrammeAgainstTheTruth) {
    const auto& lib = test::Library::get();
    BroadcastConfig config;
    config.seconds = 240;
    config.speed = 1.02;
    const auto show = make_broadcast("Test FM", 3, lib.specs, lib.outsiders, config);
    MatchConfig match;
    match.speeds = speed_grid(0.04);
    const Matcher matcher(lib.index, match);
    StationMonitor watch(matcher);
    watch.push(show.audio);
    const auto log = watch.finish();
    const auto q = compare_with_truth(log, show.plays);
    EXPECT_GE(q.true_plays, 3U);
    EXPECT_GE(q.recall(), 0.8);
    EXPECT_GE(q.precision(), 0.8);
    const std::string csv = play_log_csv("Test, FM", log, lib.index.tracks());
    EXPECT_EQ(static_cast<std::size_t>(std::ranges::count(csv, '\n')), log.size() + 1);
    EXPECT_NE(csv.find("\"Test, FM\""), std::string::npos);
}

}  // namespace
}  // namespace bmm
