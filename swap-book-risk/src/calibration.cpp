#include "sbr/calibration.hpp"

#include <algorithm>
#include <cmath>
#include <string>

namespace sbr {
namespace {

constexpr int kMaxIterations = 25;
constexpr double kTolerance = 1e-14;

struct Instrument {
    std::vector<Period> periods;
    double rate = 0.0;
    std::string name;
};

template <class Real>
struct Legs {
    Real floating;
    Real annuity;
};

template <class Real>
Legs<Real> legs(const Instrument& swap, const Curve<Real>& curve) {
    Real annuity(0.0);
    for (const Period& p : swap.periods) {
        annuity += curve.discount(p.end) * year_fraction(p.start, p.end);
    }
    // The compounded floating leg telescopes to the first discount factor less the last.
    return {curve.discount(swap.periods.front().start) - curve.discount(swap.periods.back().end),
            annuity};
}

std::vector<Instrument> build(Date today, std::span<const OisQuote> quotes) {
    if (quotes.empty()) throw InputError("a curve needs at least one quote");
    if (!LondonCalendar::instance().is_business_day(today)) {
        throw InputError(today.iso() + " is not a London business day");
    }
    std::vector<Instrument> swaps;
    for (const OisQuote& quote : quotes) {
        if (!std::isfinite(quote.rate) || std::abs(quote.rate) > 0.5) {
            throw InputError("quote for " + quote.tenor.str() + " is out of range");
        }
        // Sterling OIS start the day they are traded.
        swaps.push_back(
            {make_schedule(today, quote.tenor.after(today)), quote.rate, quote.tenor.str()});
        if (swaps.size() > 1 &&
            swaps.back().periods.back().end <= swaps[swaps.size() - 2].periods.back().end) {
            throw InputError("quotes must be in order of maturity: " + quote.tenor.str());
        }
    }
    return swaps;
}

std::vector<double> maturities(Date today, const std::vector<Instrument>& swaps) {
    std::vector<double> times;
    for (const Instrument& s : swaps) times.push_back(year_fraction(today, s.periods.back().end));
    return times;
}

struct Fit {
    std::vector<double> y;
    std::vector<double> annuities;
    LuFactors jacobian;
    int iterations = 0;
    double worst_error = 0.0;
};

Fit fit(Date today, const std::vector<Instrument>& swaps, const std::vector<double>& times,
        Interpolation interpolation) {
    const std::size_t n = swaps.size();
    Fit result;
    for (std::size_t i = 0; i < n; ++i) result.y.push_back(swaps[i].rate * times[i]);

    Tape tape;
    const Tape::Scope recording(tape);
    for (int iteration = 1; iteration <= kMaxIterations; ++iteration) {
        std::vector<double> residual(n);
        Matrix jacobian(n, n);
        result.annuities.assign(n, 0.0);
        result.worst_error = 0.0;

        tape.rewind();
        std::vector<Var> knots;
        for (const double y : result.y) knots.push_back(tape.input(y));
        const Curve<Var> curve(today, times, knots, interpolation);
        std::vector<Var> equations;
        for (std::size_t i = 0; i < n; ++i) {
            const auto [floating, annuity] = legs(swaps[i], curve);
            equations.push_back(floating - annuity * swaps[i].rate);
            residual[i] = equations.back().value();
            result.annuities[i] = annuity.value();
            result.worst_error =
                std::max(result.worst_error, std::abs(residual[i] / annuity.value()));
        }
        // One backwards pass per quote gives the exact Jacobian.
        for (std::size_t i = 0; i < n; ++i) {
            tape.backward(equations[i]);
            for (std::size_t k = 0; k < n; ++k) jacobian(i, k) = tape.adjoint(knots[k]);
        }
        result.jacobian = LuFactors(std::move(jacobian));
        result.iterations = iteration;
        if (!std::isfinite(result.worst_error)) break;
        if (result.worst_error < kTolerance) return result;

        const std::vector<double> step = result.jacobian.solve(residual);
        for (std::size_t k = 0; k < n; ++k) result.y[k] -= step[k];
    }
    // The last bits can rattle at long maturities. Anything this small is far below a quote's tick.
    if (result.worst_error < 1e-12) return result;
    std::size_t worst = 0;
    double gap = -1.0;
    const Curve<double> curve(today, times, result.y, interpolation);
    for (std::size_t i = 0; i < n; ++i) {
        const auto [floating, annuity] = legs(swaps[i], curve);
        const double error = std::abs(floating / annuity - swaps[i].rate);
        if (!(error <= gap)) {
            gap = error;
            worst = i;
        }
    }
    throw CalibrationError("the curve does not fit its quotes; the worst is " + swaps[worst].name);
}

}  // namespace

CalibratedCurve::CalibratedCurve(Date today, std::span<const OisQuote> quotes,
                                 Interpolation interpolation)
    : curve_(today, {1.0}, {0.0}, interpolation) {
    const std::vector<Instrument> swaps = build(today, quotes);
    times_ = maturities(today, swaps);
    Fit result = fit(today, swaps, times_, interpolation);
    y_ = std::move(result.y);
    annuities_ = std::move(result.annuities);
    jacobian_ = std::move(result.jacobian);
    iterations_ = result.iterations;
    worst_error_ = result.worst_error;
    curve_ = Curve<double>(today, times_, y_, interpolation);
}

std::vector<double> CalibratedCurve::quote_risk(std::span<const double> knot_risk) const {
    // Each quote q solves F(y, q) = floating(y) - q * annuity(y) = 0, so dy/dq = J^-1 diag(annuity)
    // and dV/dq = diag(annuity) J^-T dV/dy.
    std::vector<double> risk = jacobian_.solve_transposed(knot_risk);
    for (std::size_t i = 0; i < risk.size(); ++i) risk[i] *= annuities_[i];
    return risk;
}

}  // namespace sbr
