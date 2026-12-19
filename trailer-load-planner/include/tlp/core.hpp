// Core value types: millimetre geometry, orientations, a small Result type and a portable RNG.
#pragma once

#include <array>
#include <compare>
#include <cstdint>
#include <span>
#include <string>
#include <string_view>
#include <utility>
#include <variant>

namespace tlp {

/// All lengths are integer millimetres so geometry is exact (no floating-point overlap bugs).
using Mm = std::int64_t;

struct Dims {
    Mm length{0};  // along the trailer (x, nose to doors)
    Mm width{0};   // across the trailer (y)
    Mm height{0};  // up (z)

    [[nodiscard]] constexpr Mm volume() const noexcept { return length * width * height; }
    [[nodiscard]] constexpr Mm base_area() const noexcept { return length * width; }
    friend constexpr bool operator==(const Dims&, const Dims&) = default;
};

struct Point {
    Mm x{0};
    Mm y{0};
    Mm z{0};
    friend constexpr auto operator<=>(const Point&, const Point&) = default;
};

/// Axis-aligned box: half-open intervals [min, min + size).
struct Box {
    Point min;
    Dims size;

    [[nodiscard]] constexpr Mm x1() const noexcept { return min.x + size.length; }
    [[nodiscard]] constexpr Mm y1() const noexcept { return min.y + size.width; }
    [[nodiscard]] constexpr Mm z1() const noexcept { return min.z + size.height; }
    [[nodiscard]] constexpr double centre_x() const noexcept {
        return static_cast<double>(min.x) + static_cast<double>(size.length) / 2.0;
    }
    friend constexpr bool operator==(const Box&, const Box&) = default;
};

[[nodiscard]] constexpr Mm overlap_1d(Mm a0, Mm a1, Mm b0, Mm b1) noexcept {
    const Mm lo = a0 > b0 ? a0 : b0;
    const Mm hi = a1 < b1 ? a1 : b1;
    return hi > lo ? hi - lo : 0;
}

[[nodiscard]] constexpr Mm footprint_overlap(const Box& a, const Box& b) noexcept {
    return overlap_1d(a.min.x, a.x1(), b.min.x, b.x1()) *
           overlap_1d(a.min.y, a.y1(), b.min.y, b.y1());
}

/// True when the two boxes share interior volume (touching faces do not count).
[[nodiscard]] constexpr bool intersects(const Box& a, const Box& b) noexcept {
    return overlap_1d(a.min.x, a.x1(), b.min.x, b.x1()) > 0 &&
           overlap_1d(a.min.y, a.y1(), b.min.y, b.y1()) > 0 &&
           overlap_1d(a.min.z, a.z1(), b.min.z, b.z1()) > 0;
}

/// True when the boxes overlap seen from the doors (the y-z plane), i.e. one can block the other.
[[nodiscard]] constexpr bool overlaps_from_doors(const Box& a, const Box& b) noexcept {
    return overlap_1d(a.min.y, a.y1(), b.min.y, b.y1()) > 0 &&
           overlap_1d(a.min.z, a.z1(), b.min.z, b.z1()) > 0;
}

[[nodiscard]] constexpr bool inside(const Box& b, const Dims& space) noexcept {
    return b.min.x >= 0 && b.min.y >= 0 && b.min.z >= 0 && b.x1() <= space.length &&
           b.y1() <= space.width && b.z1() <= space.height;
}

/// The six axis-aligned rotations. The first two keep the item's height vertical.
enum class Orientation : std::uint8_t { kLWH, kWLH, kLHW, kHLW, kWHL, kHWL };

[[nodiscard]] constexpr Dims oriented(const Dims& d, Orientation o) noexcept {
    switch (o) {
        case Orientation::kLWH:
            return {d.length, d.width, d.height};
        case Orientation::kWLH:
            return {d.width, d.length, d.height};
        case Orientation::kLHW:
            return {d.length, d.height, d.width};
        case Orientation::kHLW:
            return {d.height, d.length, d.width};
        case Orientation::kWHL:
            return {d.width, d.height, d.length};
        case Orientation::kHWL:
            return {d.height, d.width, d.length};
    }
    return d;
}

/// Allowed rotations: "this way up" items (pallets, cages) may only turn about the vertical axis.
[[nodiscard]] std::span<const Orientation> orientations(bool upright) noexcept;
[[nodiscard]] std::string_view to_string(Orientation o) noexcept;

struct Error {
    std::string message;
};

/// Minimal expected-style result: holds either a value or an Error.
template <typename T>
class Result {
  public:
    Result(T value) : data_(std::move(value)) {}      // NOLINT(google-explicit-constructor)
    Result(Error error) : data_(std::move(error)) {}  // NOLINT(google-explicit-constructor)

    [[nodiscard]] bool ok() const noexcept { return std::holds_alternative<T>(data_); }
    explicit operator bool() const noexcept { return ok(); }
    [[nodiscard]] const T& value() const& { return std::get<T>(data_); }
    [[nodiscard]] T& value() & { return std::get<T>(data_); }
    [[nodiscard]] T&& value() && { return std::get<T>(std::move(data_)); }
    [[nodiscard]] const Error& error() const& { return std::get<Error>(data_); }

  private:
    std::variant<T, Error> data_;
};

/// SplitMix64: tiny, fast and identical on every standard library (unlike <random>'s
/// distributions), so seeded plans are reproducible on GCC, Clang and Apple clang alike.
class SplitMix64 {
  public:
    explicit constexpr SplitMix64(std::uint64_t seed) noexcept : state_(seed) {}

    constexpr std::uint64_t next() noexcept {
        state_ += 0x9E3779B97F4A7C15ULL;
        std::uint64_t z = state_;
        z = (z ^ (z >> 30U)) * 0xBF58476D1CE4E5B9ULL;
        z = (z ^ (z >> 27U)) * 0x94D049BB133111EBULL;
        return z ^ (z >> 31U);
    }
    /// Uniform in [0, n). Modulo bias is negligible for the small n used here.
    constexpr std::uint64_t below(std::uint64_t n) noexcept { return n == 0 ? 0 : next() % n; }
    /// Uniform integer in [lo, hi] inclusive.
    constexpr std::int64_t between(std::int64_t lo, std::int64_t hi) noexcept {
        return lo + static_cast<std::int64_t>(below(static_cast<std::uint64_t>(hi - lo + 1)));
    }
    constexpr double unit() noexcept {
        return static_cast<double>(next() >> 11U) * (1.0 / 9007199254740992.0);
    }

  private:
    std::uint64_t state_;
};

}  // namespace tlp
