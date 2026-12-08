#include "vro/core.hpp"

#include <gtest/gtest.h>

#include <set>

#include "vro/rng.hpp"

using namespace vro;

TEST(Time, ParsesAndFormatsHoursAndMinutes) {
    EXPECT_EQ(parse_hhmm("08:30"), hours(8) + minutes(30));
    EXPECT_EQ(parse_hhmm("8:05"), hours(8) + minutes(5));
    EXPECT_EQ(parse_hhmm("00:00"), 0);
    EXPECT_EQ(format_hhmm(hours(17) + minutes(45) + 59), "17:45");
    EXPECT_EQ(format_hhmm(*parse_hhmm("23:59")), "23:59");
}

class BadTime : public ::testing::TestWithParam<const char*> {};
TEST_P(BadTime, IsRejected) { EXPECT_FALSE(parse_hhmm(GetParam()).has_value()); }
INSTANTIATE_TEST_SUITE_P(Malformed, BadTime,
                         ::testing::Values("", "8", "24:00", "12:60", "12:5", "ab:cd", ":30",
                                           "123:00", "12-30"));

TEST(Money, FormatsPenceAsPoundsWithThousandsSeparators) {
    EXPECT_EQ(format_gbp(0), "£0.00");
    EXPECT_EQ(format_gbp(5), "£0.05");
    EXPECT_EQ(format_gbp(123456789), "£1,234,567.89");
    EXPECT_EQ(format_gbp(-150), "-£1.50");
}

TEST(Result, HoldsValueOrError) {
    Result<int> good = 4;
    Result<int> bad = Error{"nope"};
    ASSERT_TRUE(good);
    EXPECT_EQ(good.value(), 4);
    ASSERT_FALSE(bad);
    EXPECT_EQ(bad.error().message, "nope");
}

TEST(Rng, IsReproducibleAndBitExact) {
    Rng a(42);
    Rng b(42);
    for (int i = 0; i < 100; ++i) {
        EXPECT_EQ(a.next(), b.next());
    }
    // Fixed reference value: the stream must be identical on every compiler and platform.
    Rng c(1);
    EXPECT_EQ(c.next(), 0xB3F2AF6D0FC710C5ULL);
}

TEST(Rng, BoundedDrawsStayInRangeAndCoverIt) {
    Rng rng(9);
    std::set<int> seen;
    for (int i = 0; i < 2000; ++i) {
        const int v = rng.uniform_int(-3, 3);
        ASSERT_GE(v, -3);
        ASSERT_LE(v, 3);
        seen.insert(v);
        const double u = rng.uniform();
        ASSERT_GE(u, 0.0);
        ASSERT_LT(u, 1.0);
    }
    EXPECT_EQ(seen.size(), 7U);
    EXPECT_EQ(rng.below(0), 0U);
}

TEST(Rng, ShuffleIsAPermutation) {
    Rng rng(3);
    std::vector<int> v(50);
    for (int i = 0; i < 50; ++i) v[idx(i)] = i;
    rng.shuffle(v);
    std::set<int> s(v.begin(), v.end());
    EXPECT_EQ(s.size(), 50U);
    EXPECT_NE(v[0] * 1000 + v[1], 1);  // overwhelmingly unlikely to stay in order
}
