#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

#include "hyd/network.hpp"
#include "hyd/rng.hpp"
#include "hyd/solver.hpp"

namespace hyd {

/// Row-major dense matrix, just big enough for the statistics here.
struct Matrix {
    std::size_t rows = 0;
    std::size_t cols = 0;
    std::vector<double> values;

    Matrix() = default;
    Matrix(std::size_t r, std::size_t c) : rows(r), cols(c), values(r * c, 0.0) {}
    double& operator()(std::size_t r, std::size_t c) { return values[r * cols + c]; }
    double operator()(std::size_t r, std::size_t c) const { return values[r * cols + c]; }
    [[nodiscard]] std::span<const double> row(std::size_t r) const {
        return std::span{values}.subspan(r * cols, cols);
    }
};

/// Lower Cholesky factor of a symmetric positive definite matrix.
[[nodiscard]] Matrix cholesky(const Matrix& a);
/// Solves L x = b in place.
void forward_substitute(const Matrix& lower, std::span<double> b);

struct LocatorOptions {
    double demand_factor = 0.3;   ///< 0.3 is the small hours, when head losses are lowest
    double demand_spread = 0.35;  ///< relative uncertainty in each junction's demand
    double logger_noise = 0.08;   ///< m, standard deviation of one logger reading
    /// Burst sizes simulated, m, ascending. Sizes in between are interpolated.
    std::vector<double> hole_sizes{0.020, 0.025, 0.030, 0.035, 0.040, 0.045,
                                   0.050, 0.055, 0.060, 0.065, 0.070, 0.075};
    /// Signatures assume average demand, so they are off by roughly this share of the drop.
    double signature_error = 0.02;
    std::size_t noise_samples = 600;
    std::uint64_t seed = 42;
    std::size_t threads = 1;
};

/// Simulated pressure drops at every possible logger site for every (hole size, burst position),
/// plus what ordinary demand variation does there. Costs thousands of solves, so it is computed
/// once and shared by every logger layout.
struct SignatureLibrary {
    LocatorOptions options;
    std::vector<std::size_t> sites;       ///< junctions where a logger could go
    std::vector<std::size_t> candidates;  ///< junctions where a burst is considered
    std::vector<Matrix> drops;            ///< one per hole size: candidate x site
    Matrix noise;                         ///< sample x site, without logger noise
    std::vector<double> usual_head;       ///< expected head at each site with no burst
    std::size_t solves = 0;
    std::size_t unconverged = 0;
};
[[nodiscard]] SignatureLibrary build_signatures(const HydraulicSolver& solver,
                                                std::vector<std::size_t> sites,
                                                LocatorOptions options);

/// Greedy placement: repeatedly add the logger that most increases the information the readings
/// carry about where a burst is (log-determinant of signal plus noise over noise). Returns
/// positions in SignatureLibrary::sites.
[[nodiscard]] std::vector<std::size_t> place_loggers(const SignatureLibrary& library,
                                                     std::size_t count);

struct Location {
    bool detected = false;
    double anomaly = 0.0;  ///< squared Mahalanobis distance of the readings from normal
    std::size_t best = kNone;
    double hole_size = 0.0;  ///< posterior mean, m
    /// Smallest set of junctions holding 90% of the probability, most likely first.
    std::vector<std::size_t> search_area;
    std::vector<double> probability;  ///< one per SignatureLibrary::candidates
};

class BurstLocator {
  public:
    /// `loggers` are positions in library.sites.
    BurstLocator(const SignatureLibrary& library, std::vector<std::size_t> loggers);

    /// `drop[i]` is how far logger i reads below its usual head, in metres.
    [[nodiscard]] Location locate(std::span<const double> drop) const;

    [[nodiscard]] const std::vector<std::size_t>& loggers() const { return loggers_; }
    /// Anomaly score exceeded by 1% of ordinary nights.
    [[nodiscard]] double alarm_level() const { return alarm_level_; }

  private:
    const SignatureLibrary* library_;
    std::vector<std::size_t> loggers_;
    std::vector<double> mean_;        // average demand-driven deviation at each logger
    Matrix noise_factor_;             // Cholesky factor of the reading covariance
    std::vector<Matrix> signatures_;  // whitened, one per hole size
    double alarm_level_ = 0.0;
};

struct TrialSummary {
    std::size_t trials = 0;
    double detected = 0.0;          ///< share of bursts that raised the alarm
    double covered = 0.0;           ///< share of detected bursts inside the search area
    double median_error = 0.0;      ///< m, best guess to true position
    double median_baseline = 0.0;   ///< m, if crews start at the logger with the biggest drop
    double median_search_km = 0.0;  ///< main to walk inside the search area
};

/// Bursts at random junctions with random sizes, demands and logger errors, none of which the
/// locator has seen.
[[nodiscard]] TrialSummary run_trials(const HydraulicSolver& solver,
                                      const SignatureLibrary& library, const BurstLocator& locator,
                                      std::size_t trials, std::uint64_t seed);

/// One night's demands: each junction varies on its own, the total is unchanged on average.
[[nodiscard]] Conditions random_night(const Network& network, const LocatorOptions& options,
                                      Rng& rng);

}  // namespace hyd
