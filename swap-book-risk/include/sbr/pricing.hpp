#pragma once

#include <cmath>
#include <span>
#include <vector>

#include "sbr/book.hpp"
#include "sbr/calibration.hpp"
#include "sbr/market.hpp"
#include "sbr/tape.hpp"

namespace sbr {

/// Discount factors for every day out to a horizon. Twenty thousand trades share a few thousand
/// payment dates, so each date is interpolated once.
class DiscountTable {
  public:
    DiscountTable(const Curve<double>& curve, Date horizon);

    [[nodiscard]] double at(Date d) const { return factors_[static_cast<std::size_t>(d - today_)]; }
    [[nodiscard]] std::size_t days() const { return factors_.size(); }

  private:
    Date today_;
    std::vector<double> factors_;
};

/// A calibrated market, ready to value one book on one day.
class PricingContext {
  public:
    PricingContext(const Market& market, const Book& book, Interpolation interpolation);

    [[nodiscard]] const Market& market() const { return *market_; }
    [[nodiscard]] const CalibratedCurve& curve() const { return curve_; }
    [[nodiscard]] const DiscountTable& discounts() const { return discounts_; }

  private:
    const Market* market_;
    CalibratedCurve curve_;
    DiscountTable discounts_;
};

/// Market access for plain valuation.
class ValueView {
  public:
    using Real = double;
    explicit ValueView(const PricingContext& context) : context_(&context) {}

    [[nodiscard]] Date today() const { return context_->market().today; }
    [[nodiscard]] double discount(Date d) const { return context_->discounts().at(d); }
    [[nodiscard]] double vol(std::size_t node) const {
        return context_->market().vols.vols()[node];
    }
    [[nodiscard]] const Market& market() const { return context_->market(); }

  private:
    const PricingContext* context_;
};

/// Market access for risk: everything it returns is an input on the tape, and `collect` adds the
/// trade's adjoints to running totals by day and by vol node.
class AdjointView {
  public:
    using Real = Var;
    AdjointView(const PricingContext& context, Tape& tape) : context_(&context), tape_(&tape) {}

    [[nodiscard]] Date today() const { return context_->market().today; }
    [[nodiscard]] const Market& market() const { return context_->market(); }
    [[nodiscard]] Var discount(Date d) {
        return leaf(context_->discounts().at(d), static_cast<std::size_t>(d - today()), false);
    }
    [[nodiscard]] Var vol(std::size_t node) {
        return leaf(context_->market().vols.vols()[node], node, true);
    }

    void collect(std::span<double> by_day, std::span<double> by_vol) {
        for (const Leaf& l : leaves_)
            (l.is_vol ? by_vol : by_day)[l.slot] += tape_->adjoint(l.node);
        leaves_.clear();
    }

  private:
    struct Leaf {
        std::size_t slot;
        std::uint32_t node;
        bool is_vol;
    };
    Var leaf(double value, std::size_t slot, bool is_vol) {
        const Var x = tape_->input(value);
        leaves_.push_back({slot, x.node(), is_vol});
        return x;
    }

    const PricingContext* context_;
    Tape* tape_;
    std::vector<Leaf> leaves_;
};

/// Value to us of a swap. A coupon paid today counts as settled.
template <class View>
[[nodiscard]] typename View::Real swap_value(const CompiledTrade& t,
                                             std::span<const Coupon> coupons, View& view) {
    using Real = typename View::Real;
    Real value(0.0);
    Date previous_end;
    Real previous_discount(0.0);
    for (const Coupon& c : coupons) {
        if (c.end <= view.today()) continue;
        // Interest so far is known from the fixings; the rest is priced off the curve, where a
        // compounded leg is worth the difference of two discount factors.
        Real opening(1.0);
        if (c.start < view.today()) {
            opening = Real(view.market().sonia.growth(c.start, view.today()));
        } else if (c.start == previous_end) {
            opening = previous_discount;
        } else if (c.start > view.today()) {
            opening = view.discount(c.start);
        }
        const Real closing = view.discount(c.end);
        value += opening * c.notional - closing * (c.notional * (1.0 + t.rate * c.accrual));
        previous_end = c.end;
        previous_discount = closing;
    }
    return value * t.sign;
}

/// Value to us of a European swaption in the Bachelier model.
template <class View>
[[nodiscard]] typename View::Real swaption_value(const CompiledTrade& t,
                                                 std::span<const Coupon> coupons, View& view) {
    using Real = typename View::Real;
    if (t.expiry < view.today()) return Real(0.0);
    Real annuity(0.0);
    Real closing(0.0);
    for (const Coupon& c : coupons) {
        closing = view.discount(c.end);
        annuity += closing * c.accrual;
    }
    const Real opening =
        coupons.front().start == view.today() ? Real(1.0) : view.discount(coupons.front().start);
    const Real moneyness = ((opening - closing) / annuity - t.rate) * t.sign;
    const double size = coupons.front().notional * t.direction;
    const double expiry = year_fraction(view.today(), t.expiry);
    if (expiry == 0.0) {
        return value_of(moneyness) > 0.0 ? annuity * moneyness * size : Real(0.0);
    }
    Real vol(0.0);
    for (const VolGrid::Corner& corner : view.market().vols.corners(expiry, t.length)) {
        if (corner.weight != 0.0) vol += view.vol(corner.node) * corner.weight;
    }
    const Real deviation = vol * std::sqrt(expiry);
    const Real d = moneyness / deviation;
    return annuity * (moneyness * norm_cdf(d) + deviation * norm_pdf(d)) * size;
}

template <class View>
[[nodiscard]] typename View::Real trade_value(const Book& book, const CompiledTrade& t,
                                              View& view) {
    const std::span<const Coupon> coupons = book.coupons(t);
    return t.kind == Kind::Swap ? swap_value(t, coupons, view) : swaption_value(t, coupons, view);
}

/// Value of the whole book on one thread.
[[nodiscard]] double book_value(const Book& book, const PricingContext& context);

/// Cash that changes hands after `context`'s day and up to `next` (whose fixings must be known):
/// coupons, plus the exercise value of options that expired on the context's own day.
[[nodiscard]] double cash_between(const Book& book, const PricingContext& context,
                                  const Market& next);

}  // namespace sbr
