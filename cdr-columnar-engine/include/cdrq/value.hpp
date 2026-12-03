// Scalar values, column types and the calendar helpers shared by every layer.
#pragma once

#include <cstdint>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <variant>

namespace cdrq {

/// Physical types a column can hold. Timestamps are UTC seconds since the Unix epoch;
/// Date is only produced by DATE() and holds whole days since the epoch.
enum class ColumnType : std::uint8_t { Int64, Float64, String, Timestamp, Date };

[[nodiscard]] std::string_view type_name(ColumnType type) noexcept;
[[nodiscard]] constexpr bool is_integer_like(ColumnType t) noexcept {
    return t == ColumnType::Int64 || t == ColumnType::Timestamp || t == ColumnType::Date;
}
[[nodiscard]] constexpr bool is_numeric(ColumnType t) noexcept {
    return is_integer_like(t) || t == ColumnType::Float64;
}

/// A single cell as seen by results and by the reference interpreter.
/// monostate is SQL NULL.
using Value = std::variant<std::monostate, std::int64_t, double, std::string>;

[[nodiscard]] inline bool is_null(const Value& v) noexcept {
    return std::holds_alternative<std::monostate>(v);
}

/// Formats a value for display using the logical type (so timestamps print as ISO-8601).
[[nodiscard]] std::string format_value(const Value& v, ColumnType type);

/// Total order used by ORDER BY and by tests: NULL sorts after everything else.
[[nodiscard]] int compare_values(const Value& a, const Value& b) noexcept;

/// Errors raised for bad SQL, unknown columns, type mismatches and malformed input.
class QueryError : public std::runtime_error {
  public:
    explicit QueryError(const std::string& what, std::size_t position = npos)
        : std::runtime_error(what), position_(position) {}
    static constexpr std::size_t npos = static_cast<std::size_t>(-1);
    [[nodiscard]] std::size_t position() const noexcept { return position_; }

  private:
    std::size_t position_;
};

// ---- calendar -------------------------------------------------------------------------

/// Days since 1970-01-01 for a proleptic Gregorian date (Howard Hinnant's algorithm).
[[nodiscard]] constexpr std::int64_t days_from_civil(std::int64_t y, unsigned m,
                                                     unsigned d) noexcept {
    y -= m <= 2 ? 1 : 0;
    const std::int64_t era = (y >= 0 ? y : y - 399) / 400;
    const auto yoe = static_cast<unsigned>(y - era * 400);
    const unsigned doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1;
    const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + static_cast<std::int64_t>(doe) - 719468;
}

struct CivilDate {
    std::int64_t year;
    unsigned month;
    unsigned day;
};
[[nodiscard]] CivilDate civil_from_days(std::int64_t days) noexcept;

/// Floor division that rounds towards negative infinity (for pre-1970 timestamps).
[[nodiscard]] constexpr std::int64_t floor_div(std::int64_t a, std::int64_t b) noexcept {
    const std::int64_t q = a / b;
    return (a % b != 0 && ((a < 0) != (b < 0))) ? q - 1 : q;
}

/// Parses "YYYY-MM-DD", "YYYY-MM-DD HH:MM[:SS]" or "YYYY-MM-DDTHH:MM:SSZ" into epoch seconds.
[[nodiscard]] std::optional<std::int64_t> parse_timestamp(std::string_view text) noexcept;
[[nodiscard]] std::string format_timestamp(std::int64_t epoch_seconds);
[[nodiscard]] std::string format_date(std::int64_t days);

/// Strict integer and decimal parsers (whole string must be consumed).
[[nodiscard]] std::optional<std::int64_t> parse_int(std::string_view text) noexcept;
[[nodiscard]] std::optional<double> parse_double(std::string_view text) noexcept;

}  // namespace cdrq
