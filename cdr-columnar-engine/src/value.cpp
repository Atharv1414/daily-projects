#include "cdrq/value.hpp"

#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace cdrq {

std::string_view type_name(ColumnType type) noexcept {
    switch (type) {
        case ColumnType::Int64:
            return "INT64";
        case ColumnType::Float64:
            return "FLOAT64";
        case ColumnType::String:
            return "STRING";
        case ColumnType::Timestamp:
            return "TIMESTAMP";
        case ColumnType::Date:
            return "DATE";
    }
    return "?";
}

std::string format_value(const Value& v, ColumnType type) {
    if (is_null(v)) {
        return "NULL";
    }
    if (const auto* s = std::get_if<std::string>(&v)) {
        return *s;
    }
    if (const auto* d = std::get_if<double>(&v)) {
        char buf[64];
        // Small magnitudes (rates, ratios) keep four decimals; larger values keep two.
        std::snprintf(buf, sizeof buf, std::fabs(*d) < 10.0 ? "%.4f" : "%.2f", *d);
        return buf;
    }
    const std::int64_t i = std::get<std::int64_t>(v);
    if (type == ColumnType::Timestamp) {
        return format_timestamp(i);
    }
    if (type == ColumnType::Date) {
        return format_date(i);
    }
    return std::to_string(i);
}

int compare_values(const Value& a, const Value& b) noexcept {
    const bool an = is_null(a);
    const bool bn = is_null(b);
    if (an || bn) {
        return an == bn ? 0 : (an ? 1 : -1);
    }
    if (const auto* sa = std::get_if<std::string>(&a)) {
        const auto* sb = std::get_if<std::string>(&b);
        if (sb == nullptr) {
            return 1;
        }
        const int c = sa->compare(*sb);
        return (c > 0) - (c < 0);
    }
    if (std::holds_alternative<std::int64_t>(a) && std::holds_alternative<std::int64_t>(b)) {
        const auto x = std::get<std::int64_t>(a);
        const auto y = std::get<std::int64_t>(b);
        return (x > y) - (x < y);
    }
    const auto as_double = [](const Value& v) {
        if (const auto* i = std::get_if<std::int64_t>(&v)) {
            return static_cast<double>(*i);
        }
        if (const auto* d = std::get_if<double>(&v)) {
            return *d;
        }
        return 0.0;
    };
    const double x = as_double(a);
    const double y = as_double(b);
    return (x > y) - (x < y);
}

CivilDate civil_from_days(std::int64_t z) noexcept {
    z += 719468;
    const std::int64_t era = (z >= 0 ? z : z - 146096) / 146097;
    const auto doe = static_cast<unsigned>(z - era * 146097);
    const unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    const std::int64_t y = static_cast<std::int64_t>(yoe) + era * 400;
    const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const unsigned mp = (5 * doy + 2) / 153;
    const unsigned d = doy - (153 * mp + 2) / 5 + 1;
    const unsigned m = mp < 10 ? mp + 3 : mp - 9;
    return {y + (m <= 2 ? 1 : 0), m, d};
}

namespace {

std::optional<unsigned> digits(std::string_view text, std::size_t pos, std::size_t count) {
    if (pos + count > text.size()) {
        return std::nullopt;
    }
    unsigned value = 0;
    for (std::size_t i = pos; i < pos + count; ++i) {
        const char c = text[i];
        if (c < '0' || c > '9') {
            return std::nullopt;
        }
        value = value * 10 + static_cast<unsigned>(c - '0');
    }
    return value;
}

constexpr unsigned days_in_month(std::int64_t y, unsigned m) noexcept {
    constexpr unsigned kDays[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    const bool leap = (y % 4 == 0 && y % 100 != 0) || y % 400 == 0;
    return m == 2 && leap ? 29 : kDays[m - 1];
}

}  // namespace

std::optional<std::int64_t> parse_timestamp(std::string_view text) noexcept {
    const auto y = digits(text, 0, 4);
    const auto mo = digits(text, 5, 2);
    const auto d = digits(text, 8, 2);
    if (!y || !mo || !d || text[4] != '-' || text[7] != '-') {
        return std::nullopt;
    }
    if (*mo < 1 || *mo > 12 || *d < 1 || *d > days_in_month(*y, *mo)) {
        return std::nullopt;
    }
    unsigned hh = 0;
    unsigned mm = 0;
    unsigned ss = 0;
    std::size_t pos = 10;
    if (text.size() > pos) {
        if (text[pos] != ' ' && text[pos] != 'T') {
            return std::nullopt;
        }
        const auto h = digits(text, pos + 1, 2);
        const auto mi = digits(text, pos + 4, 2);
        if (!h || !mi || text[pos + 3] != ':' || *h > 23 || *mi > 59) {
            return std::nullopt;
        }
        hh = *h;
        mm = *mi;
        pos += 6;
        if (pos < text.size() && text[pos] == ':') {
            const auto s = digits(text, pos + 1, 2);
            if (!s || *s > 59) {
                return std::nullopt;
            }
            ss = *s;
            pos += 3;
        }
        if (pos < text.size() && text[pos] == 'Z') {
            ++pos;
        }
        if (pos != text.size()) {
            return std::nullopt;
        }
    }
    const std::int64_t days = days_from_civil(static_cast<std::int64_t>(*y), *mo, *d);
    return days * 86400 + static_cast<std::int64_t>(hh) * 3600 +
           static_cast<std::int64_t>(mm) * 60 + static_cast<std::int64_t>(ss);
}

std::string format_date(std::int64_t days) {
    const CivilDate c = civil_from_days(days);
    char buf[32];
    std::snprintf(buf, sizeof buf, "%04lld-%02u-%02u", static_cast<long long>(c.year), c.month,
                  c.day);
    return buf;
}

std::string format_timestamp(std::int64_t epoch_seconds) {
    const std::int64_t days = floor_div(epoch_seconds, 86400);
    const std::int64_t secs = epoch_seconds - days * 86400;
    char buf[32];
    std::snprintf(buf, sizeof buf, " %02lld:%02lld:%02lld", static_cast<long long>(secs / 3600),
                  static_cast<long long>((secs / 60) % 60), static_cast<long long>(secs % 60));
    return format_date(days) + buf;
}

std::optional<std::int64_t> parse_int(std::string_view text) noexcept {
    if (text.empty()) {
        return std::nullopt;
    }
    std::int64_t value = 0;
    const char* begin = text.data();
    if (*begin == '+') {
        ++begin;
    }
    const auto [ptr, ec] = std::from_chars(begin, text.data() + text.size(), value);
    if (ec != std::errc{} || ptr != text.data() + text.size()) {
        return std::nullopt;
    }
    return value;
}

std::optional<double> parse_double(std::string_view text) noexcept {
    if (text.empty() || text.size() > 63) {
        return std::nullopt;
    }
    // std::from_chars for double is missing from older libc++; strtod on a bounded copy is
    // portable.
    char buf[64];
    text.copy(buf, text.size());
    buf[text.size()] = '\0';
    char* end = nullptr;
    const double value = std::strtod(buf, &end);
    if (end != buf + text.size() || !std::isfinite(value)) {
        return std::nullopt;
    }
    return value;
}

}  // namespace cdrq
