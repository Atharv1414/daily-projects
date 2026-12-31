#include "vault/durability.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <random>
#include <vector>

#include "vault/parallel.hpp"

namespace vault {
namespace {

constexpr double kHoursPerYear = 8760.0;

double binomial_pmf(std::size_t trials, std::size_t successes, double p) {
    if (successes > trials) {
        return 0.0;
    }
    double log_coeff = 0.0;
    for (std::size_t i = 0; i < successes; ++i) {
        log_coeff +=
            std::log(static_cast<double>(trials - i)) - std::log(static_cast<double>(i + 1));
    }
    const double log_p = successes == 0 ? 0.0 : static_cast<double>(successes) * std::log(p);
    const double rest = static_cast<double>(trials - successes);
    const double log_q = rest == 0.0 ? 0.0 : rest * std::log1p(-p);
    return std::exp(log_coeff + log_p + log_q);
}

}  // namespace

Scheme Scheme::replication(std::size_t copies) {
    const std::size_t parity = copies == 0 ? 0 : copies - 1;
    return Scheme{std::to_string(copies) + "x replication", 1, parity};
}

double analytic_stripe_loss(const Scheme& scheme, const DurabilityParams& params) {
    if (scheme.m == 0) {
        return 1.0;
    }
    const double p_year = -std::expm1(-params.annual_failure_rate);
    const double p_window =
        -std::expm1(-params.annual_failure_rate * params.repair_hours / kHoursPerYear);
    // P(at least m further failures among the other n - 1 devices inside the window)
    const std::size_t others = scheme.n() - 1;
    double tail = 1.0;
    for (std::size_t i = 0; i < scheme.m; ++i) {
        tail -= binomial_pmf(others, i, p_window);
    }
    tail = std::max(0.0, tail);
    return std::min(1.0, static_cast<double>(scheme.n()) * p_year * tail);
}

DurabilityEstimate simulate_durability(const Scheme& scheme, const DurabilityParams& params,
                                       std::uint64_t iterations, std::uint64_t seed,
                                       std::size_t threads) {
    DurabilityEstimate estimate;
    estimate.scheme = scheme.name.empty()
                          ? std::to_string(scheme.k) + "+" + std::to_string(scheme.m)
                          : scheme.name;
    estimate.overhead = scheme.overhead();
    estimate.iterations = iterations;
    if (iterations == 0 || scheme.m == 0) {
        estimate.stripe_loss_probability = scheme.m == 0 ? 1.0 : 0.0;
        estimate.nines = 0.0;
        return estimate;
    }

    // Each worker owns a contiguous block of iterations and its own generator, so
    // the result depends on the seed and the block count, not on thread timing.
    const std::size_t blocks = 64;
    const std::uint64_t per_block = (iterations + blocks - 1) / blocks;
    std::atomic<std::uint64_t> losses{0};
    std::atomic<std::uint64_t> repairs{0};

    parallel_for(blocks, threads, [&](std::size_t block) {
        const std::uint64_t start = static_cast<std::uint64_t>(block) * per_block;
        if (start >= iterations) {
            return;
        }
        const std::uint64_t count = std::min(per_block, iterations - start);
        std::mt19937_64 rng(seed + 0x9E3779B97F4A7C15ULL * (block + 1));
        std::exponential_distribution<double> life(params.annual_failure_rate);
        std::vector<double> failures;
        failures.reserve(scheme.n());
        std::uint64_t local_losses = 0;
        std::uint64_t local_repairs = 0;

        for (std::uint64_t i = 0; i < count; ++i) {
            failures.clear();
            for (std::size_t d = 0; d < scheme.n(); ++d) {
                const double years = life(rng);
                if (years < 1.0) {
                    failures.push_back(years * kHoursPerYear);
                }
            }
            if (failures.empty()) {
                continue;
            }
            local_repairs += failures.size();
            if (failures.size() <= scheme.m) {
                continue;  // cannot lose a stripe with m or fewer failures all year
            }
            std::sort(failures.begin(), failures.end());
            // A stripe is lost when m + 1 failures fall inside one repair window.
            for (std::size_t a = 0; a + scheme.m < failures.size(); ++a) {
                if (failures[a + scheme.m] - failures[a] <= params.repair_hours) {
                    ++local_losses;
                    break;
                }
            }
        }
        losses.fetch_add(local_losses, std::memory_order_relaxed);
        repairs.fetch_add(local_repairs, std::memory_order_relaxed);
    });

    estimate.loss_events = losses.load();
    estimate.repairs = repairs.load();
    estimate.stripe_loss_probability =
        static_cast<double>(estimate.loss_events) / static_cast<double>(iterations);
    estimate.nines = estimate.stripe_loss_probability > 0.0
                         ? -std::log10(estimate.stripe_loss_probability)
                         : std::log10(static_cast<double>(iterations));
    return estimate;
}

std::vector<DurabilityEstimate> compare_schemes(const std::vector<Scheme>& schemes,
                                                const DurabilityParams& params,
                                                std::uint64_t iterations, std::uint64_t seed) {
    std::vector<DurabilityEstimate> out;
    out.reserve(schemes.size());
    for (const auto& scheme : schemes) {
        out.push_back(simulate_durability(scheme, params, iterations, seed));
    }
    return out;
}

}  // namespace vault
