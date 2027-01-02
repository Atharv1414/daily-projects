#include "disclosure/uk_time.hpp"

#include <array>
#include <charconv>
#include <chrono>
#include <cstddef>

#include "disclosure/text.hpp"

namespace disclosure {
namespace {

using namespace std::chrono;

constexpr std::array<std::string_view, 12> kMonths{"January",   "February", "March",    "April",
                                                   "May",       "June",     "July",     "August",
                                                   "September", "October",  "November", "December"};

std::optional<int> number(std::string_view text) noexcept {
    int value = 0;
    const auto* end = text.data() + text.size();
    const auto result = std::from_chars(text.data(), end, value);
    if (text.empty() || result.ec != std::errc{} || result.ptr != end) return std::nullopt;
    return value;
}

std::optional<std::int64_t> make_time(int y, int m, int d, int hh, int mm, int ss) noexcept {
    if (m < 1 || d < 1 || hh < 0 || hh > 23 || mm < 0 || mm > 59 || ss < 0 || ss > 59) {
        return std::nullopt;
    }
    const year_month_day date{year{y}, month{static_cast<unsigned>(m)},
                              day{static_cast<unsigned>(d)}};
    if (!date.ok()) return std::nullopt;
    const std::int64_t days_since = sys_days{date}.time_since_epoch().count();
    return days_since * 86400 + hh * 3600 + mm * 60 + ss;
}

std::string two(unsigned value) { return (value < 10 ? "0" : "") + std::to_string(value); }

struct Parts {
    year_month_day date;
    unsigned hour = 0;
    unsigned minute = 0;
    unsigned second = 0;
};

Parts split(std::int64_t time) {
    const sys_seconds point{seconds{time}};
    const auto midnight = floor<days>(point);
    const auto rest = static_cast<unsigned>((point - midnight).count());
    return {year_month_day{midnight}, rest / 3600, rest / 60 % 60, rest % 60};
}

/// Takes the next space-separated word from the front of `text`.
std::string_view take_word(std::string_view& text) noexcept {
    text = trim(text);
    const auto word = text.substr(0, text.find(' '));
    text.remove_prefix(word.size());
    return word;
}

}  // namespace

std::int64_t uk_offset(std::int64_t utc) noexcept {
    const auto y = year_month_day{floor<days>(sys_seconds{seconds{utc}})}.year();
    // Summer time runs between the last Sundays of March and October, changing at 01:00 UTC.
    const auto starts = sys_days{y / March / Sunday[last]} + hours{1};
    const auto ends = sys_days{y / October / Sunday[last]} + hours{1};
    const sys_seconds now{seconds{utc}};
    return now >= starts && now < ends ? 3600 : 0;
}

std::optional<std::int64_t> parse_iso(std::string_view text) noexcept {
    if (text.size() != 20 || text[4] != '-' || text[7] != '-' || text[10] != 'T' ||
        text[13] != ':' || text[16] != ':' || text[19] != 'Z') {
        return std::nullopt;
    }
    const auto y = number(text.substr(0, 4));
    const auto m = number(text.substr(5, 2));
    const auto d = number(text.substr(8, 2));
    const auto hh = number(text.substr(11, 2));
    const auto mm = number(text.substr(14, 2));
    const auto ss = number(text.substr(17, 2));
    if (!y || !m || !d || !hh || !mm || !ss) return std::nullopt;
    return make_time(*y, *m, *d, *hh, *mm, *ss);
}

std::string format_iso(std::int64_t utc) {
    const auto p = split(utc);
    return std::to_string(static_cast<int>(p.date.year())) + "-" +
           two(static_cast<unsigned>(p.date.month())) + "-" +
           two(static_cast<unsigned>(p.date.day())) + "T" + two(p.hour) + ":" + two(p.minute) +
           ":" + two(p.second) + "Z";
}

std::optional<std::int64_t> parse_clock(std::string_view text) noexcept {
    const auto d = number(take_word(text));
    const auto month_name = take_word(text);
    const auto y = number(take_word(text));
    auto clock = take_word(text);
    if (clock == "at") clock = take_word(text);
    if (!d || !y || clock.size() != 5 || clock[2] != ':' || !trim(text).empty()) {
        return std::nullopt;
    }
    const auto hh = number(clock.substr(0, 2));
    const auto mm = number(clock.substr(3, 2));
    if (!hh || !mm) return std::nullopt;
    for (std::size_t i = 0; i < kMonths.size(); ++i) {
        if (kMonths[i] == month_name)
            return make_time(*y, static_cast<int>(i) + 1, *d, *hh, *mm, 0);
    }
    return std::nullopt;
}

std::string format_clock(std::int64_t clock, bool with_at) {
    const auto p = split(clock);
    return std::to_string(static_cast<unsigned>(p.date.day())) + " " +
           std::string{kMonths[static_cast<unsigned>(p.date.month()) - 1]} + " " +
           std::to_string(static_cast<int>(p.date.year())) + (with_at ? " at " : " ") +
           two(p.hour) + ":" + two(p.minute);
}

}  // namespace disclosure
