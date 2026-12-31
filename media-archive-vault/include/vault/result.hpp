#pragma once

/// A very small `expected`-alike. The project targets C++20, where `std::expected`
/// is not available, and exceptions are reserved for genuine programming errors:
/// a missing shard or a bad checksum is an expected outcome, so it is returned.

#include <optional>
#include <string>
#include <utility>

namespace vault {

enum class ErrorCode {
    kInvalidArgument,
    kNotFound,
    kChecksumMismatch,
    kTooManyMissing,
    kSingularMatrix,
    kPlacementImpossible,
    kIoFailure,
    kCorruptManifest,
};

[[nodiscard]] std::string to_string(ErrorCode code);

struct Error {
    ErrorCode code{ErrorCode::kInvalidArgument};
    std::string message;

    [[nodiscard]] std::string describe() const { return to_string(code) + ": " + message; }
};

/// Result of an operation that can fail with an Error.
template <typename T>
class Result {
  public:
    Result(T value) : value_(std::move(value)) {}      // NOLINT(*-explicit-*)
    Result(Error error) : error_(std::move(error)) {}  // NOLINT(*-explicit-*)

    [[nodiscard]] bool ok() const noexcept { return value_.has_value(); }
    explicit operator bool() const noexcept { return ok(); }

    [[nodiscard]] const T& value() const& { return *value_; }
    [[nodiscard]] T& value() & { return *value_; }
    [[nodiscard]] T&& take() && { return std::move(*value_); }
    [[nodiscard]] const Error& error() const& { return error_; }

  private:
    std::optional<T> value_;
    Error error_{};
};

/// Result of an operation that either succeeds or fails, with nothing to return.
class Status {
  public:
    Status() = default;
    Status(Error error) : error_(std::move(error)), failed_(true) {}  // NOLINT(*-explicit-*)

    [[nodiscard]] bool ok() const noexcept { return !failed_; }
    explicit operator bool() const noexcept { return ok(); }
    [[nodiscard]] const Error& error() const& { return error_; }

  private:
    Error error_{};
    bool failed_{false};
};

[[nodiscard]] inline Error make_error(ErrorCode code, std::string message) {
    return Error{code, std::move(message)};
}

}  // namespace vault
