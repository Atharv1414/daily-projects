#pragma once

#include <algorithm>
#include <cstddef>
#include <vector>

#include "sbr/date.hpp"
#include "sbr/errors.hpp"
#include "sbr/tape.hpp"

namespace sbr {

enum class Interpolation {
    LogLinear,      ///< flat forward rates between knots
    MonotoneCubic,  ///< continuous forward rates that stay positive when the knots allow it
};

/// A discount curve held as y(t) = -ln(discount factor) at a set of knots. Written once for
/// `double` (pricing) and `Var` (risk).
template <class Real>
class Curve {
  public:
    /// `times` are the knots after today, in ACT/365 years, strictly increasing.
    Curve(Date today, const std::vector<double>& times, const std::vector<Real>& y,
          Interpolation interpolation)
        : today_(today), interpolation_(interpolation) {
        if (times.empty() || times.size() != y.size()) {
            throw InputError("a curve needs one value for every knot");
        }
        times_.reserve(times.size() + 1);
        times_.push_back(0.0);
        y_.reserve(times.size() + 1);
        y_.push_back(Real(0.0));  // money today is worth its face value
        for (std::size_t i = 0; i < times.size(); ++i) {
            if (!(times[i] > times_.back())) throw InputError("curve knots must increase");
            times_.push_back(times[i]);
            y_.push_back(y[i]);
        }
        if (interpolation_ == Interpolation::MonotoneCubic) build_slopes();
    }

    [[nodiscard]] Date today() const { return today_; }
    [[nodiscard]] Interpolation interpolation() const { return interpolation_; }

    [[nodiscard]] Real minus_log_discount(double t) const {
        if (t <= 0.0) return Real(0.0);
        const std::size_t n = times_.size();
        const std::size_t right = static_cast<std::size_t>(
            std::upper_bound(times_.begin(), times_.end(), t) - times_.begin());
        if (interpolation_ == Interpolation::LogLinear) {
            const std::size_t i =
                std::min(right, n - 1) - 1;  // past the end, extend the last piece
            const double w = (t - times_[i]) / (times_[i + 1] - times_[i]);
            return y_[i] * (1.0 - w) + y_[i + 1] * w;
        }
        if (right == n) return y_[n - 1] + slope_[n - 1] * (t - times_[n - 1]);
        const std::size_t i = right - 1;
        const double h = times_[i + 1] - times_[i];
        const double s = (t - times_[i]) / h;
        const double s2 = s * s;
        const double s3 = s2 * s;
        return y_[i] * (2.0 * s3 - 3.0 * s2 + 1.0) + slope_[i] * (h * (s3 - 2.0 * s2 + s)) +
               y_[i + 1] * (3.0 * s2 - 2.0 * s3) + slope_[i + 1] * (h * (s3 - s2));
    }

    [[nodiscard]] Real discount(Date d) const {
        return exp(-minus_log_discount(year_fraction(today_, d)));
    }

    /// Simple forward rate between two dates.
    [[nodiscard]] double forward(Date from, Date to) const {
        const double y0 = value_of(minus_log_discount(year_fraction(today_, from)));
        const double y1 = value_of(minus_log_discount(year_fraction(today_, to)));
        return (std::exp(y1 - y0) - 1.0) / year_fraction(from, to);
    }

  private:
    // Fritsch-Butland slopes: a weighted harmonic mean of the neighbouring secants, or zero where
    // they change sign. Each slope depends on three knots, so a move in one quote stays local.
    void build_slopes() {
        const std::size_t n = times_.size();
        std::vector<Real> secant(n - 1);
        for (std::size_t i = 0; i + 1 < n; ++i) {
            secant[i] = (y_[i + 1] - y_[i]) * (1.0 / (times_[i + 1] - times_[i]));
        }
        slope_.assign(n, Real(0.0));
        slope_[0] = secant.front();
        slope_[n - 1] = secant.back();
        for (std::size_t i = 1; i + 1 < n; ++i) {
            if (value_of(secant[i - 1]) * value_of(secant[i]) <= 0.0) continue;
            const double h0 = times_[i] - times_[i - 1];
            const double h1 = times_[i + 1] - times_[i];
            const double w0 = 2.0 * h1 + h0;
            const double w1 = h1 + 2.0 * h0;
            slope_[i] = Real(w0 + w1) / (Real(w0) / secant[i - 1] + Real(w1) / secant[i]);
        }
    }

    Date today_;
    Interpolation interpolation_;
    std::vector<double> times_;
    std::vector<Real> y_;
    std::vector<Real> slope_;
};

}  // namespace sbr
