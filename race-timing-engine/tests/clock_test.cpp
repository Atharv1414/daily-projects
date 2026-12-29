#include "rt/clock.hpp"

#include <gtest/gtest.h>

#include <array>
#include <cmath>
#include <cstddef>
#include <vector>

namespace rt {
namespace {

TEST(Duration, FormatsHoursMinutesSecondsAndMillis) {
    EXPECT_EQ(format_duration(0), "00:00:00.000");
    EXPECT_EQ(
        format_duration(1 * kMillisPerHour + 23 * kMillisPerMinute + 45 * kMillisPerSecond + 678),
        "01:23:45.678");
}

TEST(Duration, KeepsNegativesReadableRatherThanWrapping) {
    EXPECT_EQ(format_duration(-1500), "-00:00:01.500");
}

TEST(TimeOfDay, ParsesWithAndWithoutMillis) {
    EXPECT_EQ(parse_time_of_day("09:30:00"), 9 * kMillisPerHour + 30 * kMillisPerMinute);
    EXPECT_EQ(parse_time_of_day("09:30:00.250"), 9 * kMillisPerHour + 30 * kMillisPerMinute + 250);
}

TEST(TimeOfDay, RoundTripsThroughFormatting) {
    const Millis value = 11 * kMillisPerHour + 7 * kMillisPerMinute + 3 * kMillisPerSecond + 9;
    EXPECT_EQ(parse_time_of_day(format_time_of_day(value)), value);
}

TEST(TimeOfDay, RefusesTextThatIsNotATime) {
    EXPECT_EQ(parse_time_of_day(""), -1);
    EXPECT_EQ(parse_time_of_day("09:30"), -1);
    EXPECT_EQ(parse_time_of_day("09:70:00"), -1);
    EXPECT_EQ(parse_time_of_day("09:30:00 and a bit"), -1);
}

TEST(ClockModel, WithoutSamplesLeavesTimesAlone) {
    const ClockModel model;
    EXPECT_EQ(model.correct(12345), 12345);
    EXPECT_FALSE(model.trustworthy());
}

TEST(ClockModel, WithOneSampleCorrectsTheOffsetOnly) {
    const std::vector<SyncSample> samples{SyncSample{10000, 9000}};
    const ClockModel model = ClockModel::fit(samples);
    EXPECT_EQ(model.correct(9000), 10000);
    EXPECT_DOUBLE_EQ(model.drift_ppm(), 0.0);
    EXPECT_FALSE(model.trustworthy());  // One pulse cannot tell an offset from a drift.
}

TEST(ClockModel, RecoversOffsetAndDrift) {
    // A mat 2.5 s fast and losing 40 parts per million.
    const double offset = -2500.0;
    const double drift = 40.0;
    std::vector<SyncSample> samples;
    for (int pulse = 0; pulse < 8; ++pulse) {
        const Millis device = 8 * kMillisPerHour + pulse * 20 * kMillisPerMinute;
        const auto truth = static_cast<Millis>(std::llround(
            static_cast<double>(device) + offset + drift * 1e-6 * static_cast<double>(device)));
        samples.push_back(SyncSample{truth, device});
    }
    const ClockModel model = ClockModel::fit(samples);
    EXPECT_NEAR(model.offset_ms(), offset, 2.0);
    EXPECT_NEAR(model.drift_ppm(), drift, 0.5);
    EXPECT_TRUE(model.trustworthy());
    EXPECT_LE(model.worst_residual(), 2);
}

TEST(ClockModel, SurvivesNoiseInThePulses) {
    std::vector<SyncSample> samples;
    const std::array<Millis, 6> noise{7, -9, 4, -3, 11, -6};
    for (int pulse = 0; pulse < 6; ++pulse) {
        const Millis device = 9 * kMillisPerHour + pulse * 30 * kMillisPerMinute;
        samples.push_back(
            SyncSample{device + 1200 + noise[static_cast<std::size_t>(pulse)], device});
    }
    const ClockModel model = ClockModel::fit(samples);
    EXPECT_NEAR(model.offset_ms(), 1200.0, 25.0);
    EXPECT_TRUE(model.trustworthy());
}

TEST(ClockModel, FitsAClockThatSteppedInPiecesRatherThanRefusingIt) {
    // Ten pulses, with the clock stepping 1.5 s after the fifth: one line cannot describe it,
    // two can, and throwing the mat away would cost every runner their split.
    std::vector<SyncSample> samples;
    for (int pulse = 0; pulse < 10; ++pulse) {
        const Millis device = 9 * kMillisPerHour + pulse * 20 * kMillisPerMinute;
        const Millis jump = pulse >= 5 ? 1500 : 0;
        samples.push_back(SyncSample{device + 300 + jump, device});
    }
    const ClockModel model = ClockModel::fit(samples);
    EXPECT_EQ(model.segments().size(), 2U);
    EXPECT_LE(model.worst_residual(), 120);
    EXPECT_TRUE(model.trustworthy());
    ASSERT_EQ(model.breakpoints().size(), 1U);
    EXPECT_EQ(model.breakpoints()[0], 9 * kMillisPerHour + 5 * 20 * kMillisPerMinute);
    // Times on each side of the step are corrected by their own piece.
    EXPECT_NEAR(static_cast<double>(model.correct(9 * kMillisPerHour)),
                static_cast<double>(9 * kMillisPerHour + 300), 5.0);
    EXPECT_NEAR(static_cast<double>(model.correct(11 * kMillisPerHour)),
                static_cast<double>(11 * kMillisPerHour + 1800), 5.0);
}

TEST(ClockModel, RefusesAClockThatNoFewLinesCanDescribe) {
    // Pulses scattered by whole seconds in both directions: not a step, just a broken box.
    const std::array<Millis, 10> scatter{2400,  -1900, 3100,  -2600, 1800,
                                         -3000, 2200,  -1700, 2900,  -2400};
    std::vector<SyncSample> samples;
    for (std::size_t pulse = 0; pulse < scatter.size(); ++pulse) {
        const Millis device =
            9 * kMillisPerHour + static_cast<Millis>(pulse) * 20 * kMillisPerMinute;
        samples.push_back(SyncSample{device + scatter[pulse], device});
    }
    const ClockModel model = ClockModel::fit(samples);
    EXPECT_GT(model.worst_residual(), 120);
    EXPECT_FALSE(model.trustworthy());
    EXPECT_TRUE(model.trustworthy(5000));  // Only because the caller asked for a loose test.
}

TEST(ClockModel, DoesNotSplitAClockThatOnlyDrifted) {
    std::vector<SyncSample> samples;
    for (int pulse = 0; pulse < 10; ++pulse) {
        const Millis device = 9 * kMillisPerHour + pulse * 20 * kMillisPerMinute;
        samples.push_back(SyncSample{device + 900 + (pulse % 2 == 0 ? 8 : -8), device});
    }
    const ClockModel model = ClockModel::fit(samples);
    EXPECT_EQ(model.segments().size(), 1U);
    EXPECT_TRUE(model.breakpoints().empty());
}

}  // namespace
}  // namespace rt
