#pragma once

#include <string>
#include <utility>
#include <variant>

namespace rte {

/// A failure with a human-readable reason.
struct Error {
    std::string message;
};

/// Minimal `std::expected` stand-in (libc++ on older Apple clang lacks it).
template <typename T>
class [[nodiscard]] Result {
  public:
    Result(T value) : data_(std::move(value)) {}      // NOLINT(google-explicit-constructor)
    Result(Error error) : data_(std::move(error)) {}  // NOLINT(google-explicit-constructor)

    [[nodiscard]] bool ok() const noexcept { return std::holds_alternative<T>(data_); }
    explicit operator bool() const noexcept { return ok(); }

    [[nodiscard]] const T& value() const& { return std::get<T>(data_); }
    [[nodiscard]] T& value() & { return std::get<T>(data_); }
    [[nodiscard]] T&& value() && { return std::get<T>(std::move(data_)); }
    [[nodiscard]] const Error& error() const& { return std::get<Error>(data_); }

    const T& operator*() const& { return value(); }
    const T* operator->() const { return &value(); }

  private:
    std::variant<T, Error> data_;
};

inline Error make_error(std::string message) { return Error{std::move(message)}; }

}  // namespace rte
