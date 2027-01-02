#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace disclosure {

[[nodiscard]] constexpr char ascii_lower(char c) noexcept {
    return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c;
}

[[nodiscard]] std::string_view trim(std::string_view text) noexcept;

/// Splits text into comparable words.
///
/// Case, spacing, line wrapping and punctuation are ignored because mail programs change them.
/// Anything that can change meaning is kept: currency signs, per cent signs and minus signs.
[[nodiscard]] std::vector<std::string> words(std::string_view text);

/// 64-bit hash with a seed (wyhash-style multiply and fold). Not for security.
[[nodiscard]] std::uint64_t hash_bytes(std::string_view bytes, std::uint64_t seed = 0) noexcept;

/// Mixes two hashes into one. Order matters.
[[nodiscard]] std::uint64_t combine(std::uint64_t a, std::uint64_t b) noexcept;

[[nodiscard]] std::uint64_t hash_words(const std::vector<std::string>& tokens) noexcept;

/// Sorted, distinct hashes of every run of `width` consecutive words.
[[nodiscard]] std::vector<std::uint64_t> shingles(const std::vector<std::string>& tokens,
                                                  std::size_t width);

/// Shared items over all items, for two sorted distinct sets. Two empty sets score 0.
[[nodiscard]] double jaccard(const std::vector<std::uint64_t>& a,
                             const std::vector<std::uint64_t>& b) noexcept;

}  // namespace disclosure
