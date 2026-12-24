#pragma once

#include <span>
#include <vector>

#include "sbr/curve.hpp"
#include "sbr/linalg.hpp"
#include "sbr/market.hpp"

namespace sbr {

/// A SONIA curve that reprices every quote, plus what is needed to turn risk to its knots into
/// risk to the quotes without solving again.
class CalibratedCurve {
  public:
    CalibratedCurve(Date today, std::span<const OisQuote> quotes, Interpolation interpolation);

    [[nodiscard]] const Curve<double>& curve() const { return curve_; }
    [[nodiscard]] const std::vector<double>& knot_times() const { return times_; }
    [[nodiscard]] const std::vector<double>& knot_values() const { return y_; }
    [[nodiscard]] int iterations() const { return iterations_; }
    /// Largest gap between a quote and the rate the curve implies.
    [[nodiscard]] double worst_error() const { return worst_error_; }
    /// Value of one unit a year on the fixed leg of each quoted swap.
    [[nodiscard]] const std::vector<double>& annuities() const { return annuities_; }

    /// Turns dV/d(knot) into dV/d(quote) with the implicit function theorem: one transposed solve
    /// against the Jacobian from the last Newton step.
    [[nodiscard]] std::vector<double> quote_risk(std::span<const double> knot_risk) const;

  private:
    std::vector<double> times_;
    std::vector<double> y_;
    std::vector<double> annuities_;
    LuFactors jacobian_;
    int iterations_ = 0;
    double worst_error_ = 0.0;
    Curve<double> curve_;
};

}  // namespace sbr
