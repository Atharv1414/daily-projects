#include "disclosure/uk_time.hpp"

#include <gtest/gtest.h>

namespace disclosure {
namespace {

TEST(UkTimeTest, ClocksChangeAtOneUtcOnTheLastSundays) {
    EXPECT_EQ(uk_offset(*parse_iso("2026-03-29T00:59:59Z")), 0);
    EXPECT_EQ(uk_offset(*parse_iso("2026-03-29T01:00:00Z")), 3600);
    EXPECT_EQ(uk_offset(*parse_iso("2026-10-25T00:59:59Z")), 3600);
    EXPECT_EQ(uk_offset(*parse_iso("2026-10-25T01:00:00Z")), 0);
}

TEST(UkTimeTest, IsoRoundTrips) {
    for (const auto* text :
         {"2024-02-29T23:59:59Z", "1970-01-01T00:00:00Z", "2026-07-04T09:05:00Z"}) {
        EXPECT_EQ(format_iso(*parse_iso(text)), text);
    }
}

class BadIsoTest : public ::testing::TestWithParam<const char*> {};
TEST_P(BadIsoTest, IsRejected) { EXPECT_FALSE(parse_iso(GetParam())); }
INSTANTIATE_TEST_SUITE_P(Cases, BadIsoTest,
                         ::testing::Values("", "2025-02-29T10:00:00Z", "2026-13-01T10:00:00Z",
                                           "2026-01-01T24:00:00Z", "2026-01-01 10:00:00Z",
                                           "2026-01-01T10:00:00", "2026-01-0xT10:00:00Z"));

TEST(UkTimeTest, ReadsBothWaysOfWritingAClockTime) {
    const auto expected = parse_iso("2026-03-04T10:22:00Z");
    EXPECT_EQ(parse_clock("4 March 2026 at 10:22"), expected);
    EXPECT_EQ(parse_clock(" 4 March 2026 10:22 "), expected);
    EXPECT_EQ(format_clock(*expected, true), "4 March 2026 at 10:22");
}

TEST(UkTimeTest, RejectsThingsThatAreNotTimes) {
    for (const auto* text :
         {"Monday", "31 April 2026 at 10:22", "4 Smarch 2026 at 10:22", "4 March 2026",
          "4 March 2026 at 10:22 or so", "4 March 2026 at 9:5"}) {
        EXPECT_FALSE(parse_clock(text)) << text;
    }
}

}  // namespace
}  // namespace disclosure
