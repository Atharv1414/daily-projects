#pragma once

#include <cstdint>
#include <span>
#include <vector>

#include "cat/rng.hpp"

namespace cat {

/// Standard normal via the Marsaglia polar method.
[[nodiscard]] double sample_normal(Rng& rng);

/// Gamma(shape, scale=1) via Marsaglia and Tsang (2000), with the shape < 1 boost.
[[nodiscard]] double sample_gamma(Rng& rng, double shape);

/// Beta(a, b) as X / (X + Y) with X ~ Gamma(a), Y ~ Gamma(b).
[[nodiscard]] double sample_beta(Rng& rng, double a, double b);

/// Poisson(lambda): Knuth's product method below 30, Hörmann's PTRS above.
[[nodiscard]] std::uint32_t sample_poisson(Rng& rng, double lambda);

/// Negative binomial as a Poisson–gamma mixture with the given mean and dispersion k
/// (variance = mean + mean² / k). Models clustering of flood events in wet years.
[[nodiscard]] std::uint32_t sample_negative_binomial(Rng& rng, double mean, double k);

/// Beta parameters with the given mean and coefficient of variation. Returns {0, 0}
/// when the damage is certain (mean is 0 or 1, or cov is 0).
struct BetaParams {
    double a = 0.0;
    double b = 0.0;
    [[nodiscard]] bool degenerate() const noexcept { return a <= 0.0 || b <= 0.0; }
};
[[nodiscard]] BetaParams beta_from_mean_cov(double mean, double cov) noexcept;

/// Vose's alias method: O(1) draws from a discrete distribution (which event happened).
class AliasTable {
  public:
    AliasTable() = default;
    explicit AliasTable(std::span<const double> weights);

    [[nodiscard]] std::uint32_t sample(Rng& rng) const noexcept;
    [[nodiscard]] std::size_t size() const noexcept { return probability_.size(); }
    [[nodiscard]] double total_weight() const noexcept { return total_; }

  private:
    std::vector<double> probability_;
    std::vector<std::uint32_t> alias_;
    double total_ = 0.0;
};

}  // namespace cat
