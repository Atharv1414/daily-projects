#pragma once

#include <chrono>
#include <compare>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace sbr {

/// A calendar day, stored as days since 1970-01-01.
class Date {
  public:
    constexpr Date() = default;
    constexpr explicit Date(std::int32_t serial) : serial_(serial) {}
    Date(int year, unsigned month, unsigned day);

    /// Parses YYYY-MM-DD. Throws InputError for anything else, including 2026-02-30.
    [[nodiscard]] static Date parse(std::string_view text);

    [[nodiscard]] constexpr std::int32_t serial() const { return serial_; }
    [[nodiscard]] std::chrono::year_month_day ymd() const;
    [[nodiscard]] int year() const;
    /// 0 = Sunday ... 6 = Saturday.
    [[nodiscard]] unsigned weekday() const;
    [[nodiscard]] std::string iso() const;

    /// Adds calendar months, clamping to the end of a shorter month.
    [[nodiscard]] Date add_months(int months) const;

    friend constexpr auto operator<=>(Date, Date) = default;
    friend constexpr Date operator+(Date d, std::int32_t days) { return Date(d.serial_ + days); }
    friend constexpr Date operator-(Date d, std::int32_t days) { return Date(d.serial_ - days); }
    friend constexpr std::int32_t operator-(Date a, Date b) { return a.serial_ - b.serial_; }

  private:
    std::int32_t serial_ = 0;
};

/// ACT/365 Fixed, the sterling convention.
[[nodiscard]] constexpr double year_fraction(Date from, Date to) {
    return static_cast<double>(to - from) / 365.0;
}

/// Bank holidays in England and Wales, 1990 to 2120, from the rules plus the recent one-off
/// changes.
class LondonCalendar {
  public:
    [[nodiscard]] static const LondonCalendar& instance();

    [[nodiscard]] bool is_business_day(Date d) const;
    [[nodiscard]] Date following(Date d) const;
    /// Next business day, unless that is in the next month: then the previous one.
    [[nodiscard]] Date modified_following(Date d) const;

  private:
    LondonCalendar();
    std::vector<bool> holiday_;
};

[[nodiscard]] Date easter_sunday(int year);

/// A market tenor such as 1W, 18M or 10Y.
struct Tenor {
    int count = 0;
    char unit = 'Y';

    [[nodiscard]] static Tenor parse(std::string_view text);
    [[nodiscard]] std::string str() const;
    /// The unadjusted date this far after `from`.
    [[nodiscard]] Date after(Date from) const;
    friend bool operator==(const Tenor&, const Tenor&) = default;
};

struct Period {
    Date start;
    Date end;
};

/// Splits start..end into periods of `months`, rolling back from the end so any short period comes
/// first. Every date is moved to a London business day (modified following).
[[nodiscard]] std::vector<Period> make_schedule(Date start, Date end, int months = 12);

}  // namespace sbr
