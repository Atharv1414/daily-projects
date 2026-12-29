#pragma once

#include <cmath>
#include <cstdint>
#include <numbers>

namespace rt {

/// One round of SplitMix64. Also used as a hash: the same input always gives the same output.
[[nodiscard]] constexpr std::uint64_t mix64(std::uint64_t x) noexcept {
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30U)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27U)) * 0x94D049BB133111EBULL;
    return x ^ (x >> 31U);
}

/// Small deterministic generator. The standard library's distributions differ between
/// implementations, so the few needed here are written out.
class Rng {
  public:
    explicit Rng(std::uint64_t seed) noexcept : state_(mix64(seed)) {}

    std::uint64_t next() noexcept {
        state_ += 0x9E3779B97F4A7C15ULL;
        return mix64(state_);
    }

    /// Uniform in [0, 1).
    double uniform() noexcept { return static_cast<double>(next() >> 11U) * 0x1.0p-53; }

    /// Uniform in [low, high).
    double between(double low, double high) noexcept { return low + uniform() * (high - low); }

    /// Uniform integer in [0, bound). `bound` must be positive.
    std::uint32_t below(std::uint32_t bound) noexcept {
        return static_cast<std::uint32_t>(uniform() * static_cast<double>(bound));
    }

    /// True with probability `p`.
    bool chance(double p) noexcept { return uniform() < p; }

    /// Standard normal (Box-Muller, one value per call).
    double normal() noexcept {
        const double radius = std::sqrt(-2.0 * std::log(1.0 - uniform()));
        return radius * std::cos(2.0 * std::numbers::pi * uniform());
    }

  private:
    std::uint64_t state_;
};

}  // namespace rt
