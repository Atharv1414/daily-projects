#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace pcc {

/// xoshiro256** seeded through SplitMix64. Hand-written (rather than std::mt19937 plus
/// std::*_distribution) so that traces are bit-identical on libstdc++ and libc++.
class Rng {
  public:
    explicit Rng(std::uint64_t seed) noexcept;

    [[nodiscard]] std::uint64_t next() noexcept;
    /// Uniform double in [0, 1).
    [[nodiscard]] double uniform() noexcept;
    /// Uniform integer in [0, bound). bound must be > 0. Modulo bias is < 2^-40 for the
    /// bounds used here, which is irrelevant for simulation.
    [[nodiscard]] std::uint64_t below(std::uint64_t bound) noexcept;

  private:
    std::uint64_t s_[4]{};
};

/// Samples ranks 0..n-1 with P(rank r) proportional to 1 / (r + 1)^s, by binary search over a
/// precomputed cumulative distribution (8 bytes per item).
class ZipfSampler {
  public:
    ZipfSampler(std::size_t n, double s);

    [[nodiscard]] std::size_t sample(Rng& rng) const;
    [[nodiscard]] std::size_t size() const noexcept { return cdf_.size(); }
    /// Probability mass of a single rank (used by tests).
    [[nodiscard]] double probability(std::size_t rank) const;

  private:
    std::vector<double> cdf_;
};

}  // namespace pcc
