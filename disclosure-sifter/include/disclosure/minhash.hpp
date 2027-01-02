#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <utility>
#include <vector>

namespace disclosure {

/// A fixed-size sketch of a set. The share of equal slots in two sketches estimates how much of
/// the two sets is shared (Jaccard similarity).
using Signature = std::array<std::uint32_t, 128>;

/// One hash an item, each landing in one slot. Empty slots borrow from a full slot chosen by a
/// fixed random walk (Shrivastava, 2017), which keeps the estimate unbiased.
[[nodiscard]] Signature one_permutation_signature(std::span<const std::uint64_t> items) noexcept;

/// The textbook version: 128 hashes an item. Kept to measure the other one against.
[[nodiscard]] Signature classic_signature(std::span<const std::uint64_t> items) noexcept;

[[nodiscard]] double estimate_similarity(const Signature& a, const Signature& b) noexcept;

/// The signature is cut into bands of rows. Two texts become candidates when any band is equal.
struct Banding {
    std::size_t bands = 0;
    std::size_t rows = 0;

    friend bool operator==(const Banding&, const Banding&) = default;
};

/// Chance that two texts with this similarity become candidates.
[[nodiscard]] double catch_probability(double similarity, Banding banding) noexcept;

/// The strictest banding that still catches pairs at `threshold` with at least `target` chance.
[[nodiscard]] Banding choose_banding(double threshold, double target);

/// Every pair (a < b) that shares a band, sorted and without repeats.
[[nodiscard]] std::vector<std::pair<std::uint32_t, std::uint32_t>> candidate_pairs(
    std::span<const Signature> signatures, Banding banding, unsigned threads);

}  // namespace disclosure
