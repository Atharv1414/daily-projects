#include "cat/distributions.hpp"

#include <cmath>
#include <numbers>
#include <stdexcept>

namespace cat {

double sample_normal(Rng& rng) {
    while (true) {
        const double u = 2.0 * rng.uniform() - 1.0;
        const double v = 2.0 * rng.uniform() - 1.0;
        const double s = u * u + v * v;
        if (s > 0.0 && s < 1.0) return u * std::sqrt(-2.0 * std::log(s) / s);
    }
}

double sample_gamma(Rng& rng, double shape) {
    if (!(shape > 0.0)) throw std::invalid_argument("gamma shape must be positive");
    if (shape < 1.0) {
        // Gamma(a) = Gamma(a + 1) * U^(1/a).
        return sample_gamma(rng, shape + 1.0) * std::pow(rng.uniform_open(), 1.0 / shape);
    }
    const double d = shape - 1.0 / 3.0;
    const double c = 1.0 / std::sqrt(9.0 * d);
    while (true) {
        double x = 0.0;
        double v = 0.0;
        do {
            x = sample_normal(rng);
            v = 1.0 + c * x;
        } while (v <= 0.0);
        v = v * v * v;
        const double u = rng.uniform_open();
        if (u < 1.0 - 0.0331 * x * x * x * x) return d * v;
        if (std::log(u) < 0.5 * x * x + d * (1.0 - v + std::log(v))) return d * v;
    }
}

double sample_beta(Rng& rng, double a, double b) {
    const double x = sample_gamma(rng, a);
    const double y = sample_gamma(rng, b);
    const double sum = x + y;
    return sum > 0.0 ? x / sum : 0.0;
}

namespace {

std::uint32_t poisson_knuth(Rng& rng, double lambda) {
    const double limit = std::exp(-lambda);
    std::uint32_t k = 0;
    double product = rng.uniform_open();
    while (product > limit) {
        ++k;
        product *= rng.uniform_open();
    }
    return k;
}

// Hörmann (1993), "The transformed rejection method for generating Poisson random variables".
std::uint32_t poisson_ptrs(Rng& rng, double lambda) {
    const double slam = std::sqrt(lambda);
    const double loglam = std::log(lambda);
    const double b = 0.931 + 2.53 * slam;
    const double a = -0.059 + 0.02483 * b;
    const double inv_alpha = 1.1239 + 1.1328 / (b - 3.4);
    const double vr = 0.9277 - 3.6224 / (b - 2.0);
    while (true) {
        const double u = rng.uniform() - 0.5;
        const double v = rng.uniform_open();
        const double us = 0.5 - std::fabs(u);
        const double k = std::floor((2.0 * a / us + b) * u + lambda + 0.43);
        if (k < 0.0) continue;
        if (us >= 0.07 && v <= vr) return static_cast<std::uint32_t>(k);
        if (us < 0.013 && v > us) continue;
        const double lhs = std::log(v) + std::log(inv_alpha) - std::log(a / (us * us) + b);
        const double rhs = -lambda + k * loglam - std::lgamma(k + 1.0);
        if (lhs <= rhs) return static_cast<std::uint32_t>(k);
    }
}

}  // namespace

std::uint32_t sample_poisson(Rng& rng, double lambda) {
    if (lambda < 0.0 || !std::isfinite(lambda)) {
        throw std::invalid_argument("Poisson mean must be finite and non-negative");
    }
    if (lambda == 0.0) return 0;
    return lambda < 30.0 ? poisson_knuth(rng, lambda) : poisson_ptrs(rng, lambda);
}

std::uint32_t sample_negative_binomial(Rng& rng, double mean, double k) {
    if (!(k > 0.0)) throw std::invalid_argument("dispersion k must be positive");
    if (mean <= 0.0) return 0;
    const double lambda = sample_gamma(rng, k) * (mean / k);
    return sample_poisson(rng, lambda);
}

BetaParams beta_from_mean_cov(double mean, double cov) noexcept {
    if (mean <= 0.0 || mean >= 1.0 || cov <= 0.0) return {};
    double variance = (cov * mean) * (cov * mean);
    const double max_variance = mean * (1.0 - mean);
    // A Beta can't be wider than a Bernoulli; keep it unimodal-ish by capping at 95%.
    if (variance >= max_variance) variance = 0.95 * max_variance;
    const double common = max_variance / variance - 1.0;
    return {mean * common, (1.0 - mean) * common};
}

AliasTable::AliasTable(std::span<const double> weights) {
    const std::size_t n = weights.size();
    if (n == 0) throw std::invalid_argument("alias table needs at least one weight");
    for (const double w : weights) {
        if (w < 0.0 || !std::isfinite(w)) {
            throw std::invalid_argument("alias weights must be finite and non-negative");
        }
        total_ += w;
    }
    if (!(total_ > 0.0)) throw std::invalid_argument("alias weights sum to zero");

    probability_.assign(n, 0.0);
    alias_.assign(n, 0);
    std::vector<double> scaled(n);
    std::vector<std::uint32_t> small;
    std::vector<std::uint32_t> large;
    const double dn = static_cast<double>(n);
    for (std::size_t i = 0; i < n; ++i) {
        scaled[i] = weights[i] * dn / total_;
        (scaled[i] < 1.0 ? small : large).push_back(static_cast<std::uint32_t>(i));
    }
    while (!small.empty() && !large.empty()) {
        const std::uint32_t s = small.back();
        small.pop_back();
        const std::uint32_t l = large.back();
        probability_[s] = scaled[s];
        alias_[s] = l;
        scaled[l] = (scaled[l] + scaled[s]) - 1.0;
        if (scaled[l] < 1.0) {
            large.pop_back();
            small.push_back(l);
        }
    }
    for (const std::uint32_t i : large) probability_[i] = 1.0;
    for (const std::uint32_t i : small) probability_[i] = 1.0;  // rounding leftovers
}

std::uint32_t AliasTable::sample(Rng& rng) const noexcept {
    const auto column = static_cast<std::size_t>(rng.below(probability_.size()));
    return rng.uniform() < probability_[column] ? static_cast<std::uint32_t>(column)
                                                : alias_[column];
}

}  // namespace cat
