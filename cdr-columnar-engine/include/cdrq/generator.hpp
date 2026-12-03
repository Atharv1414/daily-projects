// Seeded generator of synthetic call detail records (CDRs) for a fictional UK mobile network.
#pragma once

#include <cstddef>
#include <cstdint>
#include <ostream>

#include "cdrq/table.hpp"

namespace cdrq {

/// Small, fast, deterministic PRNG (SplitMix64) so data is identical on every platform.
class Rng {
  public:
    explicit Rng(std::uint64_t seed) : state_(seed) {}
    std::uint64_t next() noexcept {
        std::uint64_t z = (state_ += 0x9E3779B97F4A7C15ULL);
        z = (z ^ (z >> 30U)) * 0xBF58476D1CE4E5B9ULL;
        z = (z ^ (z >> 27U)) * 0x94D049BB133111EBULL;
        return z ^ (z >> 31U);
    }
    /// Uniform in [0, n).
    std::uint64_t below(std::uint64_t n) noexcept { return n == 0 ? 0 : next() % n; }
    /// Uniform in [0, 1).
    double uniform() noexcept { return static_cast<double>(next() >> 11U) * 0x1.0p-53; }
    bool chance(double p) noexcept { return uniform() < p; }

  private:
    std::uint64_t state_;
};

struct GeneratorOptions {
    std::size_t rows = 200'000;
    std::uint64_t seed = 42;
    std::size_t subscribers = 20'000;
    int days = 30;                    // records span this many days from 2026-11-01
    double late_arrival_rate = 0.01;  // records delivered out of time order
    double duplicate_rate = 0.002;    // mediation re-sends: same record_id twice
    double unrated_rate = 0.005;      // rating failed: charge_pence is NULL
    double malformed_rate = 0.0;      // corrupt lines (for loader reject tests)
};

/// The CDR schema used by the CLI, the tests and the benchmarks.
[[nodiscard]] Schema cdr_schema();

/// Writes a header plus `rows` CDRs as CSV. Returns the number of data lines written.
std::size_t generate_cdr_csv(std::ostream& out, const GeneratorOptions& options);

}  // namespace cdrq
