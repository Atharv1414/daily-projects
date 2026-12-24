#include "sbr/date.hpp"

#include <gtest/gtest.h>

#include "sbr/errors.hpp"

namespace sbr {
namespace {

TEST(Date, ParsesAndPrints) {
    EXPECT_EQ(Date::parse("2026-12-23").iso(), "2026-12-23");
    EXPECT_EQ(Date(1970, 1, 1).serial(), 0);
    EXPECT_EQ(Date(2026, 12, 23).weekday(), 3U);
}

class BadDate : public testing::TestWithParam<const char*> {};
TEST_P(BadDate, IsRefused) { EXPECT_THROW((void)Date::parse(GetParam()), InputError); }
INSTANTIATE_TEST_SUITE_P(Cases, BadDate,
                         testing::Values("", "2026-02-30", "2026-13-01", "23/12/2026", "2026-1-023",
                                         "2026-12-2x", "-026-12-20"));

TEST(Date, AddingMonthsClampsToMonthEnd) {
    EXPECT_EQ(Date(2027, 1, 31).add_months(1), Date(2027, 2, 28));
    EXPECT_EQ(Date(2028, 1, 31).add_months(1), Date(2028, 2, 29));
    EXPECT_EQ(Date(2028, 2, 29).add_months(-12), Date(2027, 2, 28));
    EXPECT_EQ(Date(2027, 3, 15).add_months(-15), Date(2025, 12, 15));
}

TEST(Calendar, EasterMatchesPublishedDates) {
    EXPECT_EQ(easter_sunday(2024), Date(2024, 3, 31));
    EXPECT_EQ(easter_sunday(2025), Date(2025, 4, 20));
    EXPECT_EQ(easter_sunday(2026), Date(2026, 4, 5));
    EXPECT_EQ(easter_sunday(2038), Date(2038, 4, 25));
}

class BankHoliday : public testing::TestWithParam<const char*> {};
TEST_P(BankHoliday, IsNotABusinessDay) {
    const Date d = Date::parse(GetParam());
    EXPECT_NE(d.weekday(), 0U);
    EXPECT_NE(d.weekday(), 6U);
    EXPECT_FALSE(LondonCalendar::instance().is_business_day(d));
}
INSTANTIATE_TEST_SUITE_P(EnglandAndWales, BankHoliday,
                         testing::Values("2020-05-08", "2021-12-27", "2021-12-28", "2022-01-03",
                                         "2022-06-02", "2022-06-03", "2022-09-19", "2022-12-26",
                                         "2022-12-27", "2023-05-08", "2026-04-03", "2026-04-06",
                                         "2026-05-04", "2026-05-25", "2026-08-31", "2026-12-25",
                                         "2026-12-28", "2027-01-01"));

TEST(Calendar, MovedHolidaysLeaveTheOldDayOpen) {
    const auto& calendar = LondonCalendar::instance();
    EXPECT_TRUE(calendar.is_business_day(Date(2020, 5, 4)));
    EXPECT_TRUE(calendar.is_business_day(Date(2022, 5, 30)));
}

TEST(Calendar, ModifiedFollowingStaysInTheMonth) {
    const auto& calendar = LondonCalendar::instance();
    EXPECT_EQ(calendar.modified_following(Date(2026, 12, 25)), Date(2026, 12, 29));
    EXPECT_EQ(calendar.modified_following(Date(2026, 5, 31)), Date(2026, 5, 29));  // Sunday
}

TEST(Tenor, ParsesAndSteps) {
    EXPECT_EQ(Tenor::parse("18M").after(Date(2026, 12, 23)), Date(2028, 6, 23));
    EXPECT_EQ(Tenor::parse("2W").after(Date(2026, 12, 23)), Date(2027, 1, 6));
    EXPECT_EQ(Tenor::parse("10Y").str(), "10Y");
    for (const char* bad : {"", "Y", "0Y", "3D", "x3M", "9999Y"}) {
        EXPECT_THROW((void)Tenor::parse(bad), InputError) << bad;
    }
}

TEST(Schedule, PutsTheShortPeriodFirst) {
    const auto periods = make_schedule(Date(2026, 12, 23), Date(2028, 6, 23));
    ASSERT_EQ(periods.size(), 2U);
    EXPECT_EQ(periods[0].start, Date(2026, 12, 23));
    EXPECT_EQ(periods[0].end, Date(2027, 6, 23));
    EXPECT_EQ(periods[1].end, Date(2028, 6, 23));
}

TEST(Schedule, PeriodsJoinUpOnBusinessDays) {
    const auto periods = make_schedule(Date(2024, 2, 29), Date(2054, 2, 28));
    ASSERT_GE(periods.size(), 30U);
    for (std::size_t i = 0; i < periods.size(); ++i) {
        EXPECT_TRUE(LondonCalendar::instance().is_business_day(periods[i].end));
        if (i > 0) {
            EXPECT_EQ(periods[i].start, periods[i - 1].end);
        }
    }
}

TEST(Schedule, RefusesToRunBackwards) {
    EXPECT_THROW((void)make_schedule(Date(2027, 1, 4), Date(2027, 1, 4)), InputError);
    EXPECT_THROW((void)make_schedule(Date(2027, 1, 4), Date(2028, 1, 4), 0), InputError);
}

}  // namespace
}  // namespace sbr
