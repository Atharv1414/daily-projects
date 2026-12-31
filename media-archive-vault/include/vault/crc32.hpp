#pragma once

/// CRC-32 (the IEEE 802.3 polynomial, reflected), used to detect silent corruption
/// of a shard on disk. It is a check against bit rot, not against tampering.

#include <array>
#include <cstdint>
#include <span>

namespace vault {

namespace detail {

consteval std::array<std::uint32_t, 256> build_crc_table() {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < 256; ++i) {
        std::uint32_t c = i;
        for (int bit = 0; bit < 8; ++bit) {
            c = ((c & 1U) != 0) ? (0xEDB88320U ^ (c >> 1)) : (c >> 1);
        }
        table[i] = c;
    }
    return table;
}

inline constexpr std::array<std::uint32_t, 256> kCrcTable = build_crc_table();

}  // namespace detail

[[nodiscard]] inline std::uint32_t crc32(std::span<const std::uint8_t> bytes,
                                         std::uint32_t seed = 0) noexcept {
    std::uint32_t c = seed ^ 0xFFFFFFFFU;
    for (const std::uint8_t byte : bytes) {
        c = detail::kCrcTable[(c ^ byte) & 0xFFU] ^ (c >> 8);
    }
    return c ^ 0xFFFFFFFFU;
}

}  // namespace vault
