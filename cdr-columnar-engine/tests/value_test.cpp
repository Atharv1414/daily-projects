#include "cdrq/value.hpp"

#include <gtest/gtest.h>

#include "cdrq/plan.hpp"

using namespace cdrq;

TEST(Calendar, DaysFromCivilRoundTripsAcrossCenturiesAndLeapYears) {
    for (std::int64_t d = -800'000; d <= 800'000; d += 997) {
        const CivilDate c = civil_from_days(d);
        EXPECT_EQ(days_from_civil(c.year, c.month, c.day), d);
    }
    EXPECT_EQ(days_from_civil(1970, 1, 1), 0);
    EXPECT_EQ(days_from_civil(2000, 3, 1) - days_from_civil(2000, 2, 28), 2);  // 2000 is leap
    EXPECT_EQ(days_from_civil(1900, 3, 1) - days_from_civil(1900, 2, 28), 1);  // 1900 is not
}

TEST(Calendar, ParsesSupportedTimestampShapes) {
    EXPECT_EQ(parse_timestamp("1970-01-01"), 0);
    EXPECT_EQ(parse_timestamp("1970-01-01 00:01"), 60);
    EXPECT_EQ(parse_timestamp("2026-11-03 18:00:05"), parse_timestamp("2026-11-03T18:00:05Z"));
    EXPECT_EQ(format_timestamp(*parse_timestamp("2026-11-03 18:00:05")), "2026-11-03 18:00:05");
}

TEST(Calendar, RejectsImpossibleDatesAndTrailingJunk) {
    for (const char* bad : {"2026-02-29", "2026-13-01", "2026-11-31", "2026-11-03 24:00",
                            "2026-11-03 10:61", "2026/11/03", "2026-11-03 10:00:00+01", ""}) {
        EXPECT_FALSE(parse_timestamp(bad).has_value()) << bad;
    }
    EXPECT_TRUE(parse_timestamp("2024-02-29").has_value());
}

TEST(Calendar, ScalarFunctionsHandlePreEpochTimestamps) {
    const std::int64_t ts = *parse_timestamp("1969-12-31 23:30:00");
    EXPECT_EQ(apply_scalar(ScalarFn::Hour, ts), 23);
    EXPECT_EQ(format_date(apply_scalar(ScalarFn::Date, ts)), "1969-12-31");
    EXPECT_EQ(apply_scalar(ScalarFn::Weekday, ts), 3);                              // a Wednesday
    EXPECT_EQ(apply_scalar(ScalarFn::Weekday, *parse_timestamp("2026-11-30")), 1);  // Monday
    EXPECT_EQ(apply_scalar(ScalarFn::Weekday, *parse_timestamp("2026-11-29")), 7);  // Sunday
}

TEST(Values, NumberParsersAreStrict) {
    EXPECT_EQ(parse_int("-42"), -42);
    EXPECT_EQ(parse_int("+7"), 7);
    EXPECT_FALSE(parse_int("4.2").has_value());
    EXPECT_FALSE(parse_int("99999999999999999999").has_value());
    EXPECT_DOUBLE_EQ(*parse_double("12.50"), 12.5);
    EXPECT_FALSE(parse_double("12.5abc").has_value());
    EXPECT_FALSE(parse_double("inf").has_value());
}

TEST(Values, CompareSortsNullsLastAndMixesIntAndDouble) {
    EXPECT_LT(compare_values(Value{std::int64_t{1}}, Value{1.5}), 0);
    EXPECT_EQ(compare_values(Value{std::int64_t{2}}, Value{2.0}), 0);
    EXPECT_GT(compare_values(Value{}, Value{std::int64_t{1}}), 0);
    EXPECT_EQ(compare_values(Value{}, Value{}), 0);
    EXPECT_LT(compare_values(Value{std::string("a")}, Value{std::string("b")}), 0);
}
