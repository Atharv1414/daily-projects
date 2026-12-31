#pragma once

/// How much durability a coding scheme actually buys.
///
/// The question a storage engineer is asked is not "is Reed-Solomon clever" but
/// "how many copies do we pay for, and what is the chance of losing a programme in
/// a year". This module answers it twice: once by Monte Carlo over device failure
/// times, and once by a closed-form approximation, so the two can check each other.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace vault {

struct Scheme {
    std::string name;
    std::size_t k{1};
    std::size_t m{2};

    [[nodiscard]] std::size_t n() const noexcept { return k + m; }
    /// Bytes stored for each byte of programme.
    [[nodiscard]] double overhead() const noexcept {
        return static_cast<double>(n()) / static_cast<double>(k);
    }
    /// Three-way replication is the k = 1, m = 2 special case of the same code.
    [[nodiscard]] static Scheme replication(std::size_t copies);
};

struct DurabilityParams {
    /// Annualised failure rate of one disk. 2% is a common field figure for
    /// enterprise drives in their steady years.
    double annual_failure_rate{0.02};
    /// Hours from a disk dying to its shards being rebuilt elsewhere.
    double repair_hours{12.0};
};

struct DurabilityEstimate {
    std::string scheme;
    double overhead{0.0};
    double stripe_loss_probability{0.0};
    double nines{0.0};  // -log10(probability of losing a stripe in a year)
    std::uint64_t iterations{0};
    std::uint64_t loss_events{0};
    std::uint64_t repairs{0};  // first failures that had to be rebuilt
};

/// Monte Carlo: draws a failure time for each of the n devices holding a stripe and
/// asks whether more than m of them were down inside one repair window.
[[nodiscard]] DurabilityEstimate simulate_durability(const Scheme& scheme,
                                                     const DurabilityParams& params,
                                                     std::uint64_t iterations, std::uint64_t seed,
                                                     std::size_t threads = 0);

/// Closed form: n chances of a first failure, each followed by a binomial race
/// against the repair window. Accurate while failures are rare, which they are.
[[nodiscard]] double analytic_stripe_loss(const Scheme& scheme, const DurabilityParams& params);

/// Runs the simulation for several schemes with the same parameters and seed.
[[nodiscard]] std::vector<DurabilityEstimate> compare_schemes(const std::vector<Scheme>& schemes,
                                                              const DurabilityParams& params,
                                                              std::uint64_t iterations,
                                                              std::uint64_t seed);

}  // namespace vault
