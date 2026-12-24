#include "sbr/risk.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <numeric>
#include <stdexcept>

#include "sbr/errors.hpp"
#include "sbr/parallel.hpp"

namespace sbr {
namespace {

const Date kToday(2026, 12, 23);

double largest(const std::vector<double>& values) {
    double most = 0.0;
    for (const double v : values) most = std::max(most, std::abs(v));
    return most;
}

class RiskByCurve : public testing::TestWithParam<Interpolation> {
  protected:
    RiskConfig config{.interpolation = GetParam(), .threads = 2};
    Market market = sample_market(kToday);
    Book book = sample_book(kToday, 300, 42);
};
INSTANTIATE_TEST_SUITE_P(Curves, RiskByCurve,
                         testing::Values(Interpolation::LogLinear, Interpolation::MonotoneCubic),
                         [](const auto& chosen) {
                             return chosen.param == Interpolation::LogLinear ? "LogLinear"
                                                                             : "MonotoneCubic";
                         });

TEST_P(RiskByCurve, AdjointMatchesBumping) {
    const RiskReport fast = adjoint_risk(book, market, config);
    const RiskReport slow = bumped_risk(book, market, config, 1e-6);
    EXPECT_NEAR(fast.value, slow.value, 1e-9 * std::abs(slow.value));
    ASSERT_EQ(fast.delta.size(), 24U);
    ASSERT_EQ(fast.vega.size(), 42U);
    for (std::size_t i = 0; i < fast.delta.size(); ++i) {
        EXPECT_NEAR(fast.delta[i], slow.delta[i], 1e-6 * largest(slow.delta)) << i;
    }
    for (std::size_t i = 0; i < fast.vega.size(); ++i) {
        EXPECT_NEAR(fast.vega[i], slow.vega[i], 1e-6 * largest(slow.vega)) << i;
    }
}

TEST_P(RiskByCurve, AParSwapOnlyHasRiskToItsOwnQuote) {
    const CalibratedCurve fitted(kToday, market.quotes, GetParam());
    for (const std::size_t i : {std::size_t{0}, std::size_t{7}, std::size_t{16}, std::size_t{23}}) {
        Book one;
        one.add({.id = "PAR",
                 .notional = 1e6,
                 .rate = market.quotes[i].rate,
                 .start = kToday,
                 .end = market.quotes[i].tenor.after(kToday)});
        const RiskReport risk = adjoint_risk(one, market, config);
        for (std::size_t j = 0; j < risk.delta.size(); ++j) {
            const double expected = i == j ? 1e6 * fitted.annuities()[i] * 1e-4 : 0.0;
            EXPECT_NEAR(risk.delta[j], expected, 1e-8) << i << ", " << j;
        }
    }
}

TEST_P(RiskByCurve, TheHedgeFlattensEveryDelta) {
    const RiskReport before = adjoint_risk(book, market, config);
    const CalibratedCurve fitted(kToday, market.quotes, GetParam());
    const std::vector<double> hedge = hedge_notionals(before, fitted);
    for (std::size_t i = 0; i < hedge.size(); ++i) {
        if (hedge[i] == 0.0) continue;  // nothing in this book reaches 50 years
        book.add({.id = "H" + std::to_string(i),
                  .side = hedge[i] > 0 ? Side::Pay : Side::Receive,
                  .notional = std::abs(hedge[i]),
                  .rate = market.quotes[i].rate,
                  .start = kToday,
                  .end = market.quotes[i].tenor.after(kToday)});
    }
    const RiskReport after = adjoint_risk(book, market, config);
    EXPECT_LT(largest(after.delta), 1e-8 * largest(before.delta));
    EXPECT_NEAR(after.value, before.value, 1.0);  // par swaps cost nothing
}

TEST_P(RiskByCurve, GammaIsSymmetric) {
    // Each row comes from bumping a different quote, so symmetry is a real check.
    const Matrix g = curvature(book, market, config, 1e-5).gamma;
    double most = 0.0;
    for (std::size_t i = 0; i < g.rows(); ++i) most = std::max(most, std::abs(g(i, i)));
    for (std::size_t i = 0; i < g.rows(); ++i) {
        for (std::size_t j = 0; j < i; ++j) EXPECT_NEAR(g(i, j), g(j, i), 1e-4 * most);
    }
}

TEST(Curvature, VannaMatchesTheChangeInVega) {
    const Market market = sample_market(kToday);
    const Book book = sample_book(kToday, 200, 4);
    const RiskConfig config{.threads = 2};
    const Curvature c = curvature(book, market, config);
    // The other way round: move one vol and watch a delta.
    const std::size_t node = 4 * 6 + 3;  // 5Y into 10Y
    const std::size_t quote = 16;        // 10Y
    Market up = market;
    Market down = market;
    up.vols.set(node, market.vols.vols()[node] + 1e-5);
    down.vols.set(node, market.vols.vols()[node] - 1e-5);
    const double other = (adjoint_risk(book, up, config).delta[quote] -
                          adjoint_risk(book, down, config).delta[quote]) /
                         0.2;
    EXPECT_NEAR(c.vanna(quote, node), other, 1e-4 * std::abs(other) + 1e-6);
}

TEST(Risk, IsIdenticalOnAnyNumberOfThreads) {
    const Market market = sample_market(kToday);
    const Book book = sample_book(kToday, 2100, 9);  // five chunks
    const RiskReport one = adjoint_risk(book, market, {.threads = 1});
    for (const unsigned threads : {2U, 5U, 16U}) {
        const RiskReport many = adjoint_risk(book, market, {.threads = threads});
        EXPECT_EQ(one.value, many.value);
        EXPECT_EQ(one.delta, many.delta);
        EXPECT_EQ(one.vega, many.vega);
    }
}

TEST(Risk, OfAnEmptyBookIsZero) {
    const RiskReport risk = adjoint_risk(Book{}, sample_market(kToday), {});
    EXPECT_EQ(risk.value, 0.0);
    EXPECT_EQ(largest(risk.delta), 0.0);
    EXPECT_EQ(largest(risk.vega), 0.0);
}

struct TwoDays {
    Market today = sample_market(kToday);
    Market next = today;
    TwoDays() {
        next.today = Date(2026, 12, 24);
        next.sonia = today.sonia.extended(0.0373);
    }
};

TEST(Explain, AccountsForAnOrdinaryDay) {
    TwoDays days;
    days.next = shifted(days.next, sample_history(days.today, 1, 3).front());
    const Book book = sample_book(kToday, 600, 5);
    const PnlExplain p = explain(book, days.today, days.next, {.threads = 2});
    // Compared with the size of the pieces, because on a hedged book they nearly cancel.
    const double pieces = std::abs(p.delta) + std::abs(p.gamma) + std::abs(p.vega);
    EXPECT_LT(std::abs(p.unexplained()), 0.02 * pieces);
}

TEST(Explain, IsAllCarryWhenNothingMoves) {
    const TwoDays days;
    const PnlExplain p = explain(sample_book(kToday, 100, 5), days.today, days.next, {});
    EXPECT_EQ(p.delta, 0.0);
    EXPECT_EQ(p.gamma, 0.0);
    EXPECT_EQ(p.vega, 0.0);
    EXPECT_NEAR(p.actual, p.carry, 1e-6);
}

TEST(Explain, ACouponPaidOvernightIsNotALoss) {
    const TwoDays days;
    Book book;
    book.add({.id = "LAST",
              .side = Side::Receive,
              .notional = 100e6,
              .rate = 0.05,
              .start = Date(2025, 12, 24),
              .end = Date(2026, 12, 24)});
    const PnlExplain p = explain(book, days.today, days.next, {});
    EXPECT_GT(p.cash, 5e5);
    EXPECT_LT(std::abs(p.carry), 500.0);  // a day's interest on the coupon, not the coupon
}

TEST(Explain, AnExpiringOptionPaysItsExerciseValue) {
    const TwoDays days;
    Book book;
    book.add({.id = "EXP",
              .kind = Kind::Swaption,
              .notional = 100e6,
              .rate = 0.03,
              .start = kToday,
              .end = kToday.add_months(60),
              .expiry = kToday});
    const PnlExplain p = explain(book, days.today, days.next, {});
    EXPECT_GT(p.cash, 1e6);
    EXPECT_NEAR(p.actual, 0.0, 1e-6);
}

TEST(Explain, NeedsConsecutiveDaysAndTheFixing) {
    TwoDays days;
    const Book book = sample_book(kToday, 10, 5);
    Market late = days.next;
    late.today = Date(2026, 12, 29);
    EXPECT_THROW((void)explain(book, days.today, late, {}), InputError);
    Market unfixed = days.next;
    unfixed.sonia = days.today.sonia;
    EXPECT_THROW((void)explain(book, days.today, unfixed, {}), InputError);
}

TEST(TailRisk, PicksTheRightDays) {
    std::vector<double> pnl(500);
    std::iota(pnl.begin(), pnl.end(), -500.0);  // losses of 500, 499, 498 ...
    const TailRisk risk = tail_risk(pnl);
    EXPECT_DOUBLE_EQ(risk.var_99, 495.0);                               // five days are worse
    EXPECT_NEAR(risk.es_975, (12 * 494.5 + 0.5 * 488.0) / 12.5, 1e-9);  // 12.5 days
    EXPECT_THROW((void)tail_risk({}), InputError);
}

TEST(Scenarios, TheSecondOrderShrinksTheEstimatesError) {
    const Market market = sample_market(kToday);
    const Book book = sample_book(kToday, 400, 8);
    const RiskConfig config{.threads = 2};
    const Taylor taylor = expand(book, market, config);
    const auto moves = sample_history(market, 60, 1);
    const ScenarioResult r = run_scenarios(book, market, moves, taylor, config);
    double linear = 0.0;
    double curved = 0.0;
    for (std::size_t i = 0; i < moves.size(); ++i) {
        linear += std::abs(r.delta_only[i] - r.full[i]);
        curved += std::abs(r.second_order[i] - r.full[i]);
    }
    EXPECT_LT(curved, 0.2 * linear);
}

TEST(Scenarios, AMoveOfTheWrongShapeIsRefused) {
    const Market market = sample_market(kToday);
    EXPECT_THROW((void)shifted(market, MarketMove{}), InputError);
    Taylor taylor;
    taylor.first.delta = {1.0};
    EXPECT_THROW((void)taylor.delta_pnl(MarketMove{}), InputError);
}

TEST(ParallelFor, PassesOnTheFirstFailure) {
    std::atomic<int> done{0};
    EXPECT_THROW(parallel_for(1000, 4,
                              [&done](std::size_t i) {
                                  if (i == 3) throw std::runtime_error("no");
                                  ++done;
                              }),
                 std::runtime_error);
    EXPECT_LT(done.load(), 1000);
}

}  // namespace
}  // namespace sbr
