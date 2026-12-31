#pragma once

/// Arithmetic in the Galois field GF(2^8), the field Reed-Solomon coding is built on.
///
/// Every byte is an element of the field. Addition is XOR (so it is its own inverse,
/// which is why erasure coding can "subtract" a shard by XOR-ing it back out again).
/// Multiplication is polynomial multiplication modulo the primitive polynomial
/// 0x11D, done here with discrete logarithm tables so that a product is two table
/// look-ups and an addition.

#include <array>
#include <cstdint>
#include <span>

namespace vault::gf {

/// The primitive polynomial x^8 + x^4 + x^3 + x^2 + 1, as used by Intel ISA-L and
/// the classic Plank implementations, so test vectors are comparable.
inline constexpr std::uint16_t kPolynomial = 0x11D;

namespace detail {

struct Tables {
    std::array<std::uint8_t, 256> log{};
    std::array<std::uint8_t, 512> exp{};  // doubled so exp[a + b] never needs a modulo
};

consteval Tables build_tables() {
    Tables t{};
    std::uint16_t x = 1;
    for (std::uint16_t i = 0; i < 255; ++i) {
        t.exp[i] = static_cast<std::uint8_t>(x);
        t.log[static_cast<std::size_t>(x)] = static_cast<std::uint8_t>(i);
        x = static_cast<std::uint16_t>(x << 1);
        if ((x & 0x100U) != 0) {
            x = static_cast<std::uint16_t>(x ^ kPolynomial);
        }
    }
    for (std::uint16_t i = 255; i < 512; ++i) {
        t.exp[i] = t.exp[i - 255];
    }
    return t;
}

inline constexpr Tables kTables = build_tables();

}  // namespace detail

/// Field multiplication. Zero is absorbing; everything else is exp(log a + log b).
[[nodiscard]] constexpr std::uint8_t mul(std::uint8_t a, std::uint8_t b) noexcept {
    if (a == 0 || b == 0) {
        return 0;
    }
    const auto sum = static_cast<std::uint16_t>(detail::kTables.log[a] + detail::kTables.log[b]);
    return detail::kTables.exp[sum];
}

/// Multiplicative inverse. inv(0) is defined as 0 so callers can stay branch-free;
/// division guards against it separately.
[[nodiscard]] constexpr std::uint8_t inv(std::uint8_t a) noexcept {
    if (a == 0) {
        return 0;
    }
    return detail::kTables.exp[255 - detail::kTables.log[a]];
}

[[nodiscard]] constexpr std::uint8_t div(std::uint8_t a, std::uint8_t b) noexcept {
    if (a == 0 || b == 0) {
        return 0;
    }
    const auto diff =
        static_cast<std::uint16_t>(255 + detail::kTables.log[a] - detail::kTables.log[b]);
    return detail::kTables.exp[diff];
}

/// a raised to a non-negative power, by repeated squaring in the exponent domain.
[[nodiscard]] constexpr std::uint8_t pow(std::uint8_t a, std::uint32_t n) noexcept {
    if (a == 0) {
        return n == 0 ? 1 : 0;
    }
    const auto logarithm = static_cast<std::uint32_t>(detail::kTables.log[a]);
    return detail::kTables.exp[(logarithm * n) % 255];
}

/// A 256-entry row of the multiplication table, so a whole shard can be scaled with
/// one look-up per byte instead of two.
[[nodiscard]] inline std::array<std::uint8_t, 256> mul_row(std::uint8_t coeff) noexcept {
    std::array<std::uint8_t, 256> row{};
    for (std::size_t i = 0; i < row.size(); ++i) {
        row[i] = mul(coeff, static_cast<std::uint8_t>(i));
    }
    return row;
}

/// dst ^= coeff * src, the inner loop of both encoding and reconstruction.
inline void mul_add(std::span<std::uint8_t> dst, std::span<const std::uint8_t> src,
                    const std::array<std::uint8_t, 256>& row) noexcept {
    const std::size_t n = dst.size() < src.size() ? dst.size() : src.size();
    for (std::size_t i = 0; i < n; ++i) {
        dst[i] ^= row[src[i]];
    }
}

}  // namespace vault::gf
