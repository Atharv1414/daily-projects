#include "rjp/time.hpp"

#include <gtest/gtest.h>

using namespace rjp;

TEST(Time, ParsesHoursMinutesAndSeconds) {
    EXPECT_EQ(parse_time("08:05"), hms(8, 5));
    EXPECT_EQ(parse_time("23:59:30"), hms(23, 59, 30));
    EXPECT_EQ(parse_time(" 07:00\r"), hms(7, 0));
}

TEST(Time, AcceptsServiceDayTimesPastMidnight) { EXPECT_EQ(parse_time("25:10:00"), hms(25, 10)); }

class BadTimes : public ::testing::TestWithParam<const char*> {};
TEST_P(BadTimes, AreRejected) { EXPECT_FALSE(parse_time(GetParam()).has_value()); }
INSTANTIATE_TEST_SUITE_P(Time, BadTimes,
                         ::testing::Values("", "8", "08:60", "08:00:61", "ab:cd", "-1:00", "08:5x",
                                           "99:00", "08::00"));

TEST(Time, FormatsWithDayMarkerAndDurations) {
    EXPECT_EQ(format_time(hms(9, 5)), "09:05");
    EXPECT_EQ(format_time(hms(24, 40)), "00:40+1");
    EXPECT_EQ(format_time(hms(9, 5, 7)), "09:05:07");
    EXPECT_EQ(format_time(kUnreachable), "--:--");
    EXPECT_EQ(format_duration(minutes(42)), "42m");
    EXPECT_EQ(format_duration(minutes(125)), "2h 05m");
}
