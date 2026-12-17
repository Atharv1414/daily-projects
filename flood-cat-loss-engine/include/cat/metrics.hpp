#pragma once

#include <span>
#include <string>
#include <vector>

#include "cat/reinsurance.hpp"
#include "cat/simulation.hpp"

namespace cat {

/// Empirical loss at a return period from annual losses: the ceil(N/T)-th largest value.
[[nodiscard]] double loss_at_return_period(std::span<const double> sorted_descending, double t);

/// Tail value at risk: the mean of the ceil(N/T) largest annual losses.
[[nodiscard]] double tail_value_at_risk(std::span<const double> sorted_descending, double t);

[[nodiscard]] std::vector<double> sorted_descending(std::vector<double> values);

struct EpPoint {
    double return_period = 0.0;
    double oep = 0.0;   ///< occurrence exceedance: largest single event in the year
    double aep = 0.0;   ///< aggregate exceedance: all events in the year together
    double tvar = 0.0;  ///< AEP tail value at risk
};

struct LossSummary {
    double aal = 0.0;     ///< average annual loss
    double aal_se = 0.0;  ///< its Monte Carlo standard error
    double sd = 0.0;
    std::vector<EpPoint> points;
};

enum class Basis { Gross, Net };

[[nodiscard]] LossSummary summarise(const YearLossTable& ylt, Basis basis,
                                    std::span<const double> return_periods);

struct LayerSummary {
    std::string name;
    double expected_loss = 0.0;
    double attach_probability = 0.0;   ///< share of years with any recovery
    double exhaust_probability = 0.0;  ///< share of years using the whole aggregate limit
    double expected_reinstatement = 0.0;
    double premium = 0.0;
    double loss_on_line = 0.0;  ///< expected loss / limit
    double loss_ratio = 0.0;    ///< expected loss / (premium + reinstatement premium)
};

[[nodiscard]] std::vector<LayerSummary> summarise_layers(const YearLossTable& ylt,
                                                         const Programme& programme);

/// Average annual loss implied by an event loss table: Σ rate × loss. Exact for Poisson
/// years with mean damage, so it checks the simulation.
[[nodiscard]] double analytic_aal(std::span<const EventLoss> elt) noexcept;

/// OEP at return period T estimated in `batches` independent slices, giving a mean and a
/// standard error for how settled the tail number is.
struct Estimate {
    double mean = 0.0;
    double se = 0.0;
};
[[nodiscard]] Estimate batched_oep(const YearLossTable& ylt, double t, std::size_t batches);

}  // namespace cat
