#include "sbr/date.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <cstdio>

#include "sbr/errors.hpp"

namespace sbr {
namespace chr = std::chrono;

namespace {

constexpr int kFirstYear = 1990;
constexpr int kLastYear = 2120;

int parse_int(std::string_view text, std::string_view whole) {
    int value = 0;
    const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
    if (error != std::errc{} || end != text.data() + text.size() || value < 0) {
        throw InputError("not a valid date or tenor: '" + std::string(whole) + "'");
    }
    return value;
}

Date monday_on_or_after(Date d) {
    while (d.weekday() != 1) d = d + 1;
    return d;
}

Date last_monday(int year, unsigned month) {
    Date d = Date(year, month, 31);
    while (d.weekday() != 1) d = d - 1;
    return d;
}

std::vector<Date> holidays_in(int year) {
    std::vector<Date> days;
    // New Year's Day, moved to Monday from a weekend.
    Date new_year(year, 1, 1);
    while (new_year.weekday() == 0 || new_year.weekday() == 6) new_year = new_year + 1;
    days.push_back(new_year);

    const Date easter = easter_sunday(year);
    days.push_back(easter - 2);
    days.push_back(easter + 1);

    // One-off moves: VE Day 75 (2020) and the Platinum Jubilee (2022).
    days.push_back(year == 2020 ? Date(2020, 5, 8) : monday_on_or_after(Date(year, 5, 1)));
    days.push_back(year == 2022 ? Date(2022, 6, 2) : last_monday(year, 5));
    days.push_back(last_monday(year, 8));
    if (year == 2022) {
        days.push_back(Date(2022, 6, 3));
        days.push_back(Date(2022, 9, 19));
    }
    if (year == 2023) days.push_back(Date(2023, 5, 8));

    // Christmas and Boxing Day: two weekdays from the 25th, skipping the weekend.
    const Date christmas(year, 12, 25);
    switch (christmas.weekday()) {
        case 5:  // Friday: Boxing Day moves to Monday
            days.push_back(christmas);
            days.push_back(christmas + 3);
            break;
        case 6:  // Saturday: Monday and Tuesday
            days.push_back(christmas + 2);
            days.push_back(christmas + 3);
            break;
        case 0:  // Sunday: Monday is Boxing Day, Tuesday the substitute
            days.push_back(christmas + 1);
            days.push_back(christmas + 2);
            break;
        default:
            days.push_back(christmas);
            days.push_back(christmas + 1);
            break;
    }
    return days;
}

}  // namespace

Date::Date(int year, unsigned month, unsigned day) {
    const chr::year_month_day ymd{chr::year{year}, chr::month{month}, chr::day{day}};
    if (!ymd.ok()) throw InputError("no such day in the calendar");
    serial_ = static_cast<std::int32_t>(chr::sys_days{ymd}.time_since_epoch().count());
}

Date Date::parse(std::string_view text) {
    if (text.size() != 10 || text[4] != '-' || text[7] != '-') {
        throw InputError("expected YYYY-MM-DD, got '" + std::string(text) + "'");
    }
    return Date(parse_int(text.substr(0, 4), text),
                static_cast<unsigned>(parse_int(text.substr(5, 2), text)),
                static_cast<unsigned>(parse_int(text.substr(8, 2), text)));
}

chr::year_month_day Date::ymd() const { return chr::sys_days{chr::days{serial_}}; }

int Date::year() const { return static_cast<int>(ymd().year()); }

unsigned Date::weekday() const {
    return chr::weekday{chr::sys_days{chr::days{serial_}}}.c_encoding();
}

std::string Date::iso() const {
    const auto d = ymd();
    std::array<char, 32> text{};
    std::snprintf(text.data(), text.size(), "%04d-%02u-%02u", static_cast<int>(d.year()),
                  static_cast<unsigned>(d.month()), static_cast<unsigned>(d.day()));
    return text.data();
}

Date Date::add_months(int months) const {
    const auto from = ymd();
    const auto target = chr::year_month{from.year(), from.month()} + chr::months{months};
    const auto last = chr::year_month_day_last{target.year(), chr::month_day_last{target.month()}};
    const auto day = std::min(from.day(), last.day());
    return Date(static_cast<int>(target.year()), static_cast<unsigned>(target.month()),
                static_cast<unsigned>(day));
}

Date easter_sunday(int year) {
    // The anonymous Gregorian algorithm (Meeus/Jones/Butcher).
    const int a = year % 19;
    const int b = year / 100;
    const int c = year % 100;
    const int g = (8 * b + 13) / 25;
    const int h = (19 * a + b - b / 4 - g + 15) % 30;
    const int m = (a + 11 * h) / 319;
    const int r = (2 * (b % 4) + 2 * (c / 4) - c % 4 - h + m + 32) % 7;
    const int month = (h - m + r + 90) / 25;
    const int day = (h - m + r + month + 19) % 32;
    return Date(year, static_cast<unsigned>(month), static_cast<unsigned>(day));
}

LondonCalendar::LondonCalendar() {
    const Date first(kFirstYear, 1, 1);
    holiday_.assign(static_cast<std::size_t>(Date(kLastYear, 12, 31) - first) + 1, false);
    for (int year = kFirstYear; year <= kLastYear; ++year) {
        for (const Date d : holidays_in(year)) {
            holiday_[static_cast<std::size_t>(d - first)] = true;
        }
    }
}

const LondonCalendar& LondonCalendar::instance() {
    static const LondonCalendar calendar;
    return calendar;
}

bool LondonCalendar::is_business_day(Date d) const {
    const unsigned weekday = d.weekday();
    if (weekday == 0 || weekday == 6) return false;
    const std::int32_t offset = d - Date(kFirstYear, 1, 1);
    if (offset < 0 || static_cast<std::size_t>(offset) >= holiday_.size()) {
        throw InputError("date outside the holiday calendar: " + d.iso());
    }
    return !holiday_[static_cast<std::size_t>(offset)];
}

Date LondonCalendar::following(Date d) const {
    while (!is_business_day(d)) d = d + 1;
    return d;
}

Date LondonCalendar::modified_following(Date d) const {
    const Date next = following(d);
    if (next.ymd().month() == d.ymd().month()) return next;
    while (!is_business_day(d)) d = d - 1;
    return d;
}

Tenor Tenor::parse(std::string_view text) {
    if (text.size() < 2) throw InputError("not a tenor: '" + std::string(text) + "'");
    const char unit = text.back();
    if (unit != 'W' && unit != 'M' && unit != 'Y') {
        throw InputError("tenor must end in W, M or Y: '" + std::string(text) + "'");
    }
    const int count = parse_int(text.substr(0, text.size() - 1), text);
    if (count == 0 || count > 1200) throw InputError("tenor out of range: " + std::string(text));
    return {count, unit};
}

std::string Tenor::str() const { return std::to_string(count) + unit; }

Date Tenor::after(Date from) const {
    if (unit == 'W') return from + 7 * count;
    return from.add_months(unit == 'M' ? count : 12 * count);
}

std::vector<Period> make_schedule(Date start, Date end, int months) {
    if (end <= start) throw InputError("a schedule must end after it starts");
    if (months <= 0) throw InputError("a schedule needs a positive period");
    std::vector<Date> dates{end};
    for (int k = 1;; ++k) {
        // Always step from the end date, so month-end clamping never accumulates.
        const Date d = end.add_months(-months * k);
        if (d <= start) break;
        dates.push_back(d);
    }
    dates.push_back(start);
    std::ranges::reverse(dates);

    const auto& calendar = LondonCalendar::instance();
    std::vector<Period> periods;
    periods.reserve(dates.size() - 1);
    for (std::size_t i = 0; i + 1 < dates.size(); ++i) {
        const Period p{calendar.modified_following(dates[i]),
                       calendar.modified_following(dates[i + 1])};
        if (p.start < p.end) periods.push_back(p);  // a stub can vanish over a long weekend
    }
    return periods;
}

}  // namespace sbr
