#include "sbr/calibration.hpp"

#include <gtest/gtest.h>

#include <cmath>
#include <random>

namespace sbr {
namespace {

const Date kToday(2026, 12, 23);

class Calibration : public testing::TestWithParam<Interpolation> {};
INSTANTIATE_TEST_SUITE_P(Curves, Calibration,
                         testing::Values(Interpolation::LogLinear, Interpolation::MonotoneCubic),
                         [](const auto& chosen) {
                             return chosen.param == Interpolation::LogLinear ? "LogLinear"
                                                                             : "MonotoneCubic";
                         });

double par_rate(const Curve<double>& curve, const Tenor& tenor) {
    double annuity = 0.0;
    const auto periods = make_schedule(kToday, tenor.after(kToday));
    for (const Period& p : periods) {
        annuity += year_fraction(p.start, p.end) * curve.discount(p.end);
    }
    return (1.0 - curve.discount(periods.back().end)) / annuity;
}

TEST_P(Calibration, RepricesEveryQuote) {
    const Market market = sample_market(kToday);
    const CalibratedCurve fitted(kToday, market.quotes, GetParam());
    for (const OisQuote& q : market.quotes) {
        EXPECT_NEAR(par_rate(fitted.curve(), q.tenor), q.rate, 1e-12) << q.tenor.str();
    }
    EXPECT_LE(fitted.iterations(), 8);
}

TEST_P(Calibration, SurvivesNegativeAndInvertedRates) {
    std::vector<OisQuote> quotes = sample_market(kToday).quotes;
    for (std::size_t i = 0; i < quotes.size(); ++i) {
        quotes[i].rate = 0.02 - 0.0015 * static_cast<double>(i);  // 2% down to -1.45%
    }
    const CalibratedCurve fitted(kToday, quotes, GetParam());
    for (const OisQuote& q : quotes) EXPECT_NEAR(par_rate(fitted.curve(), q.tenor), q.rate, 1e-12);
}

TEST_P(Calibration, QuoteRiskMatchesRefitting) {
    // Sensitivity of an arbitrary mix of discount factors, by the implicit function theorem and by
    // moving each quote and fitting again.
    const Market market = sample_market(kToday);
    const std::vector<std::pair<Date, double>> flows = {
        {kToday + 45, 3.0}, {kToday + 700, -2.0}, {kToday + 4000, 5.0}, {kToday + 16000, 1.5}};
    const auto value = [&](const std::vector<OisQuote>& quotes) {
        const CalibratedCurve fitted(kToday, quotes, GetParam());
        double total = 0.0;
        for (const auto& [date, amount] : flows) total += amount * fitted.curve().discount(date);
        return total;
    };

    const CalibratedCurve fitted(kToday, market.quotes, GetParam());
    Tape tape;
    const Tape::Scope recording(tape);
    std::vector<Var> knots;
    for (const double y : fitted.knot_values()) knots.push_back(tape.input(y));
    const Curve<Var> curve(kToday, fitted.knot_times(), knots, GetParam());
    Var total(0.0);
    for (const auto& [date, amount] : flows) total += curve.discount(date) * amount;
    tape.backward(total);
    std::vector<double> knot_risk;
    for (const Var& k : knots) knot_risk.push_back(tape.adjoint(k));
    const std::vector<double> risk = fitted.quote_risk(knot_risk);

    for (std::size_t i = 0; i < market.quotes.size(); ++i) {
        const double h = 1e-6;
        auto up = market.quotes;
        auto down = market.quotes;
        up[i].rate += h;
        down[i].rate -= h;
        EXPECT_NEAR(risk[i], (value(up) - value(down)) / (2 * h), 1e-5) << up[i].tenor.str();
    }
}

TEST(Curve, CubicForwardsAreContinuousAndLinearOnesJump) {
    const Market market = sample_market(kToday);
    const auto biggest_jump = [&](Interpolation interpolation) {
        const CalibratedCurve fitted(kToday, market.quotes, interpolation);
        double jump = 0.0;
        for (std::int32_t d = 400; d < 3600; ++d) {
            const double a = fitted.curve().forward(kToday + d, kToday + d + 1);
            const double b = fitted.curve().forward(kToday + d + 1, kToday + d + 2);
            jump = std::max(jump, std::abs(b - a));
        }
        return jump * 1e4;
    };
    EXPECT_GT(biggest_jump(Interpolation::LogLinear), 10.0);
    EXPECT_LT(biggest_jump(Interpolation::MonotoneCubic), 0.3);
}

TEST(Curve, NoNegativeForwardsWhenDiscountsFall) {
    // A kinked set of knots that makes an ordinary cubic spline overshoot.
    const Curve<double> curve(kToday, {1, 2, 3, 4, 5}, {0.05, 0.051, 0.052, 0.15, 0.151},
                              Interpolation::MonotoneCubic);
    for (std::int32_t d = 0; d < 2200; ++d) {
        EXPECT_GE(curve.forward(kToday + d, kToday + d + 1), 0.0) << d;
    }
}

TEST(Curve, RefusesBadKnots) {
    EXPECT_THROW(Curve<double>(kToday, {}, {}, Interpolation::LogLinear), InputError);
    EXPECT_THROW(Curve<double>(kToday, {1, 1}, {0, 0}, Interpolation::LogLinear), InputError);
    EXPECT_THROW(Curve<double>(kToday, {1, 2}, {0}, Interpolation::LogLinear), InputError);
}

TEST(CalibrationErrors, NameTheProblem) {
    const auto fit = [](Date today, std::vector<OisQuote> quotes) {
        return CalibratedCurve(today, quotes, Interpolation::LogLinear);
    };
    EXPECT_THROW(fit(kToday, {}), InputError);
    EXPECT_THROW(fit(kToday, {{{2, 'Y'}, 0.03}, {{1, 'Y'}, 0.03}}), InputError);
    EXPECT_THROW(fit(kToday, {{{1, 'Y'}, std::nan("")}}), InputError);
    EXPECT_THROW(fit(Date(2026, 12, 25), {{{1, 'Y'}, 0.03}}), InputError);
    // 1% for ten years and then 30% for twelve has no positive discount factor to match it.
    EXPECT_THROW(fit(kToday, {{{10, 'Y'}, 0.01}, {{12, 'Y'}, 0.30}}), CalibrationError);
}

TEST(Linalg, SolvesWithAMatrixAndItsTranspose) {
    std::mt19937 engine(11);
    const std::size_t n = 12;
    Matrix a(n, n);
    std::vector<double> x(n);
    for (std::size_t r = 0; r < n; ++r) {
        x[r] = static_cast<double>(r) - 4.0;
        for (std::size_t c = 0; c < n; ++c)
            a(r, c) = static_cast<double>(engine() % 1000) / 500 - 1;
    }
    a(0, 0) = 0.0;  // needs a pivot
    std::vector<double> ax(n);
    std::vector<double> atx(n);
    for (std::size_t r = 0; r < n; ++r) {
        for (std::size_t c = 0; c < n; ++c) {
            ax[r] += a(r, c) * x[c];
            atx[r] += a(c, r) * x[c];
        }
    }
    const LuFactors lu(a);
    const auto s = lu.solve(ax);
    const auto t = lu.solve_transposed(atx);
    for (std::size_t i = 0; i < n; ++i) {
        EXPECT_NEAR(s[i], x[i], 1e-9);
        EXPECT_NEAR(t[i], x[i], 1e-9);
    }
    EXPECT_THROW(LuFactors(Matrix(3, 3)), CalibrationError);
}

}  // namespace
}  // namespace sbr
