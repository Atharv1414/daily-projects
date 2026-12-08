#pragma once

// Small shared building blocks: time of day, a Result type and index helpers.

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <variant>

namespace vro {

/// Seconds since midnight. Every time in the solver is an integer number of seconds, so
/// schedules are exact and results do not depend on floating-point rounding.
using Seconds = std::int32_t;
/// Money in pence. Integer costs keep comparisons exact and runs reproducible.
using Pence = std::int64_t;

constexpr Seconds hours(int h) { return h * 3600; }
constexpr Seconds minutes(int m) { return m * 60; }

/// Parses "08:30" or "8:30". Returns nothing for malformed or out-of-range input.
[[nodiscard]] std::optional<Seconds> parse_hhmm(std::string_view text);
/// Formats as zero-padded "HH:MM" (seconds are truncated).
[[nodiscard]] std::string format_hhmm(Seconds t);
/// Formats pence as "£1,234.56".
[[nodiscard]] std::string format_gbp(Pence pence);

/// Converts a non-negative int node id to a vector index without sign-conversion warnings.
constexpr std::size_t idx(int i) { return static_cast<std::size_t>(i); }

struct Error {
    std::string message;
};

/// A value or an error, in the spirit of std::expected (which is C++23).
template <class T>
class [[nodiscard]] Result {
  public:
    Result(T value) : v_(std::move(value)) {}      // NOLINT(google-explicit-constructor)
    Result(Error error) : v_(std::move(error)) {}  // NOLINT(google-explicit-constructor)

    [[nodiscard]] bool ok() const { return std::holds_alternative<T>(v_); }
    explicit operator bool() const { return ok(); }
    [[nodiscard]] T& value() & { return std::get<T>(v_); }
    [[nodiscard]] const T& value() const& { return std::get<T>(v_); }
    [[nodiscard]] T&& value() && { return std::get<T>(std::move(v_)); }
    [[nodiscard]] const Error& error() const { return std::get<Error>(v_); }

  private:
    std::variant<T, Error> v_;
};

}  // namespace vro
