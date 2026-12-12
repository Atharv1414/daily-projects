#pragma once

#include <compare>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <string_view>

#include "rte/result.hpp"

namespace rte {

/// An IPv4 address in host byte order.
using Addr = std::uint32_t;

/// Network mask for a prefix length 0..32.
[[nodiscard]] constexpr Addr mask_for(int length) noexcept {
    return length <= 0 ? Addr{0} : (length >= 32 ? ~Addr{0} : ~Addr{0} << (32 - length));
}

/// A canonical CIDR prefix: host bits are always zero.
struct Prefix {
    Addr network = 0;
    int length = 0;

    [[nodiscard]] constexpr bool contains(Addr addr) const noexcept {
        return (addr & mask_for(length)) == network;
    }
    [[nodiscard]] constexpr bool contains(const Prefix& other) const noexcept {
        return other.length >= length && contains(other.network);
    }
    [[nodiscard]] constexpr Addr first() const noexcept { return network; }
    [[nodiscard]] constexpr Addr last() const noexcept { return network | ~mask_for(length); }

    friend constexpr bool operator==(const Prefix&, const Prefix&) = default;
    friend constexpr auto operator<=>(const Prefix&, const Prefix&) = default;
};

/// Builds a canonical prefix by clearing host bits.
[[nodiscard]] constexpr Prefix make_prefix(Addr addr, int length) noexcept {
    return Prefix{addr & mask_for(length), length};
}

/// Builds an address from four octets.
[[nodiscard]] constexpr Addr make_addr(unsigned a, unsigned b, unsigned c, unsigned d) noexcept {
    return static_cast<Addr>((a << 24) | (b << 16) | (c << 8) | d);
}

/// Parses dotted-quad text. Rejects leading zeros ("010.1.1.1"), which some
/// parsers read as octal, and anything other than four decimal octets.
Result<Addr> parse_addr(std::string_view text);

/// Parses "a.b.c.d/len". Rejects prefixes with host bits set, because a
/// non-canonical prefix in a routing feed is almost always an operator error.
Result<Prefix> parse_prefix(std::string_view text);

std::string format_addr(Addr addr);
std::string format_prefix(const Prefix& prefix);

struct PrefixHash {
    std::size_t operator()(const Prefix& p) const noexcept {
        const auto key =
            (static_cast<std::uint64_t>(p.network) << 6) | static_cast<std::uint64_t>(p.length);
        // SplitMix64 finaliser: addresses are highly structured, std::hash is identity.
        auto z = key + 0x9E3779B97F4A7C15ULL;
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
        return static_cast<std::size_t>(z ^ (z >> 31));
    }
};

}  // namespace rte
