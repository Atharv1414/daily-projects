#pragma once

#include <cstdint>
#include <string_view>

namespace pcc {

/// SplitMix64 finaliser: a cheap, well-mixed 64-bit bijection.
[[nodiscard]] constexpr std::uint64_t mix64(std::uint64_t x) noexcept {
    x ^= x >> 30U;
    x *= 0xbf58476d1ce4e5b9ULL;
    x ^= x >> 27U;
    x *= 0x94d049bb133111ebULL;
    x ^= x >> 31U;
    return x;
}

/// FNV-1a over the bytes of a string.
[[nodiscard]] constexpr std::uint64_t fnv1a(std::string_view text) noexcept {
    std::uint64_t h = 0xcbf29ce484222325ULL;
    for (const char c : text) {
        h ^= static_cast<std::uint64_t>(static_cast<unsigned char>(c));
        h *= 0x100000001b3ULL;
    }
    return h;
}

/// Hash used for string keys everywhere in the cache.
[[nodiscard]] constexpr std::uint64_t hash_key(std::string_view text) noexcept {
    return mix64(fnv1a(text));
}

}  // namespace pcc
