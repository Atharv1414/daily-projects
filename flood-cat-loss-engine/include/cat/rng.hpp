#pragma once

#include <cstdint>

namespace cat {

/// SplitMix64 finaliser: a strong 64-bit mixing function, used to derive independent seeds.
[[nodiscard]] constexpr std::uint64_t splitmix64(std::uint64_t x) noexcept {
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30U)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27U)) * 0x94D049BB133111EBULL;
    return x ^ (x >> 31U);
}

/// xoshiro256** generator. Each simulated year gets its own stream, derived from
/// (seed, year), so the result never depends on how years are spread over threads.
class Rng {
  public:
    constexpr explicit Rng(std::uint64_t seed) noexcept {
        std::uint64_t s = seed;
        for (auto& word : state_) {
            s = splitmix64(s);
            word = s;
        }
    }

    [[nodiscard]] static constexpr Rng for_stream(std::uint64_t seed,
                                                  std::uint64_t stream) noexcept {
        return Rng(splitmix64(seed ^ splitmix64(stream + 0x632BE59BD9B4E019ULL)));
    }

    constexpr std::uint64_t next() noexcept {
        const std::uint64_t result = rotl(state_[1] * 5U, 7U) * 9U;
        const std::uint64_t t = state_[1] << 17U;
        state_[2] ^= state_[0];
        state_[3] ^= state_[1];
        state_[1] ^= state_[2];
        state_[0] ^= state_[3];
        state_[2] ^= t;
        state_[3] = rotl(state_[3], 45U);
        return result;
    }

    /// Uniform on [0, 1).
    constexpr double uniform() noexcept { return static_cast<double>(next() >> 11U) * 0x1.0p-53; }

    /// Uniform on (0, 1): safe to take a logarithm of.
    constexpr double uniform_open() noexcept {
        return (static_cast<double>(next() >> 11U) + 0.5) * 0x1.0p-53;
    }

    /// Uniform integer in [0, n). n must be > 0.
    constexpr std::uint64_t below(std::uint64_t n) noexcept {
        // Rejection keeps it exactly uniform; the loop almost never repeats.
        const std::uint64_t limit = UINT64_MAX - (UINT64_MAX % n);
        std::uint64_t x = next();
        while (x >= limit) x = next();
        return x % n;
    }

  private:
    [[nodiscard]] static constexpr std::uint64_t rotl(std::uint64_t x, unsigned k) noexcept {
        return (x << k) | (x >> (64U - k));
    }

    std::uint64_t state_[4]{};
};

}  // namespace cat
