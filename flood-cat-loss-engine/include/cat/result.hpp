#pragma once

#include <stdexcept>
#include <string>
#include <utility>
#include <variant>

namespace cat {

/// An error with a human-readable message (and, for parsers, the line it came from).
struct Error {
    std::string message;
};

/// A small stand-in for std::expected, which Apple clang's libc++ ships late.
template <typename T>
class [[nodiscard]] Result {
  public:
    Result(T value) : value_(std::move(value)) {}      // NOLINT(google-explicit-constructor)
    Result(Error error) : value_(std::move(error)) {}  // NOLINT(google-explicit-constructor)

    [[nodiscard]] bool ok() const noexcept { return std::holds_alternative<T>(value_); }
    explicit operator bool() const noexcept { return ok(); }

    [[nodiscard]] const T& value() const& {
        if (!ok()) throw std::logic_error("Result::value() on error: " + error().message);
        return std::get<T>(value_);
    }
    [[nodiscard]] T&& value() && {
        if (!ok()) throw std::logic_error("Result::value() on error: " + error().message);
        return std::get<T>(std::move(value_));
    }
    [[nodiscard]] const Error& error() const& { return std::get<Error>(value_); }

  private:
    std::variant<T, Error> value_;
};

}  // namespace cat
