#include "sbr/pricing.hpp"

#include <gtest/gtest.h>

#include <cmath>
#include <numbers>

#include "sbr/errors.hpp"

namespace sbr {
namespace {

const Date kToday(2026, 12, 23);
constexpr auto kCubic = Interpolation::MonotoneCubic;

double value(const Trade& trade, const Market& market) {
    Book book;
    book.add(trade);
    return book_value(book, PricingContext(market, book, kCubic));
}

Trade swap(Date start, Date end, double rate, Side side = Side::Pay) {
    return {.id = "S", .side = side, .notional = 10e6, .rate = rate, .start = start, .end = end};
}

Trade option(Date expiry, int years, double strike, Side side) {
    return {.id = "O",
            .kind = Kind::Swaption,
            .side = side,
            .notional = 10e6,
            .rate = strike,
            .start = expiry,
            .end = expiry.add_months(12 * years),
            .expiry = expiry};
}

TEST(Swap, AtTheQuotedRateIsWorthNothing) {
    const Market market = sample_market(kToday);
    for (const OisQuote& q : market.quotes) {
        EXPECT_NEAR(value(swap(kToday, q.tenor.after(kToday), q.rate), market), 0.0, 1e-4)
            << q.tenor.str();
    }
}

TEST(Swap, PayerAndReceiverCancel) {
    const Market market = sample_market(kToday);
    const Date start(2024, 3, 1);
    const Date end(2034, 3, 1);
    EXPECT_NEAR(value(swap(start, end, 0.02), market),
                -value(swap(start, end, 0.02, Side::Receive), market), 1e-6);
}

TEST(Swap, PartWayThroughACouponUsesTheFixingsSoFar) {
    const Market market = sample_market(kToday);
    const Date start(2026, 9, 23);
    const Date end(2027, 9, 23);
    const PricingContext context(market, Book{}, kCubic);
    const double discount = context.curve().curve().discount(end);
    // What the coupon will pay: growth to date, times growth the curve implies, less fixed.
    const double accrued = market.sonia.growth(start, kToday);
    const double expected =
        10e6 * discount * (accrued / discount - 1.0 - 0.03 * year_fraction(start, end));
    EXPECT_NEAR(value(swap(start, end, 0.03), market), expected, 1e-5);
}

TEST(Swap, CouponPaidTodayIsAlreadySettled) {
    const Market market = sample_market(kToday);
    EXPECT_EQ(value(swap(Date(2025, 12, 23), kToday, 0.01), market), 0.0);
}

TEST(Swap, AmortisingNotionalRunsDown) {
    Trade t = swap(kToday, kToday.add_months(60), 0.03);
    t.amortisation = 0.25;
    Book book;
    book.add(t);
    const auto coupons = book.coupons(book.compiled()[0]);
    ASSERT_EQ(coupons.size(), 4U);  // fully repaid after the fourth coupon
    EXPECT_DOUBLE_EQ(coupons[3].notional, 2.5e6);
}

TEST(Swap, MissingFixingsAreAnError) {
    Market market = sample_market(kToday);
    market.sonia = SoniaIndex(Date(2026, 12, 1), std::vector<double>(16, 0.037));
    EXPECT_THROW((void)value(swap(Date(2026, 9, 23), Date(2027, 9, 23), 0.03), market), InputError);
}

TEST(Swaption, AtTheMoneyMatchesTheClosedForm) {
    const Market market = sample_market(kToday);
    const Date expiry(2028, 12, 22);
    const PricingContext context(market, Book{}, kCubic);
    const auto& curve = context.curve().curve();
    double annuity = 0.0;
    const auto periods = make_schedule(expiry, expiry.add_months(60));
    for (const Period& p : periods) {
        annuity += year_fraction(p.start, p.end) * curve.discount(p.end);
    }
    const double forward = (curve.discount(expiry) - curve.discount(periods.back().end)) / annuity;
    const double t = year_fraction(kToday, expiry);
    double vol = 0.0;
    for (const auto& c : market.vols.corners(t, year_fraction(expiry, expiry.add_months(60)))) {
        vol += c.weight * market.vols.vols()[c.node];
    }
    EXPECT_NEAR(value(option(expiry, 5, forward, Side::Pay), market),
                10e6 * annuity * vol * std::sqrt(t / (2.0 * std::numbers::pi)), 1e-4);
}

class Parity : public testing::TestWithParam<double> {};
TEST_P(Parity, PayerLessReceiverIsTheForwardSwap) {
    const Market market = sample_market(kToday);
    const Date expiry(2028, 12, 22);
    const double strike = GetParam();
    const double options = value(option(expiry, 10, strike, Side::Pay), market) -
                           value(option(expiry, 10, strike, Side::Receive), market);
    EXPECT_NEAR(options, value(swap(expiry, expiry.add_months(120), strike), market), 1e-5);
}
INSTANTIATE_TEST_SUITE_P(Strikes, Parity, testing::Values(-0.01, 0.01, 0.0385, 0.045, 0.09));

TEST(Swaption, OnExpiryDayIsWorthExerciseAndNothingAfter) {
    const Market market = sample_market(kToday);
    const double exercise = value(swap(kToday, kToday.add_months(60), 0.03), market);
    ASSERT_GT(exercise, 0.0);
    EXPECT_NEAR(value(option(kToday, 5, 0.03, Side::Pay), market), exercise, 1e-6);
    EXPECT_EQ(value(option(kToday, 5, 0.03, Side::Receive), market), 0.0);
    EXPECT_EQ(value(option(kToday - 1, 5, 0.03, Side::Pay), market), 0.0);
}

TEST(Swaption, SoldIsTheMirrorOfBought) {
    const Market market = sample_market(kToday);
    Trade t = option(Date(2027, 12, 23), 10, 0.04, Side::Pay);
    const double bought = value(t, market);
    t.sold = true;
    EXPECT_GT(bought, 0.0);
    EXPECT_DOUBLE_EQ(value(t, market), -bought);
}

TEST(SoniaIndex, CompoundsOverBusinessDaysOnly) {
    // Thursday 17, Friday 18 (three days' interest), Monday 21 December 2026.
    const SoniaIndex index(Date(2026, 12, 17), {0.04, 0.05, 0.06});
    EXPECT_EQ(index.known_to(), Date(2026, 12, 22));
    EXPECT_DOUBLE_EQ(index.growth(Date(2026, 12, 17), Date(2026, 12, 22)),
                     (1 + 0.04 / 365) * (1 + 0.05 * 3 / 365) * (1 + 0.06 / 365));
    EXPECT_THROW((void)index.growth(Date(2026, 12, 16), Date(2026, 12, 18)), InputError);
    EXPECT_THROW((void)index.growth(Date(2026, 12, 17), Date(2026, 12, 23)), InputError);
    EXPECT_THROW(SoniaIndex(Date(2026, 12, 19), {}), InputError);
}

TEST(VolGrid, InterpolatesInsideAndIsFlatOutside) {
    const VolGrid grid({1, 2}, {5, 10}, {0.006, 0.008, 0.007, 0.009});
    const auto at = [&grid](double e, double l) {
        double vol = 0.0;
        double weight = 0.0;
        for (const auto& c : grid.corners(e, l)) {
            vol += c.weight * grid.vols()[c.node];
            weight += c.weight;
        }
        EXPECT_NEAR(weight, 1.0, 1e-15);
        return vol;
    };
    EXPECT_NEAR(at(1.5, 7.5), 0.0075, 1e-15);
    EXPECT_NEAR(at(2, 10), 0.009, 1e-15);
    EXPECT_NEAR(at(0.1, 1), 0.006, 1e-15);
    EXPECT_NEAR(at(30, 50), 0.009, 1e-15);
    EXPECT_THROW(VolGrid({2, 1}, {5}, {0.1, 0.1}), InputError);
    EXPECT_THROW(VolGrid({1}, {5}, {-0.01}), InputError);
    EXPECT_THROW(VolGrid({1}, {5}, {0.01, 0.01}), InputError);
}

}  // namespace
}  // namespace sbr
