#include "sbr/pricing.hpp"

#include <algorithm>

#include "sbr/errors.hpp"

namespace sbr {

DiscountTable::DiscountTable(const Curve<double>& curve, Date horizon) : today_(curve.today()) {
    const std::int32_t days = std::max(horizon - today_, 0) + 1;
    factors_.reserve(static_cast<std::size_t>(days));
    for (std::int32_t d = 0; d < days; ++d) factors_.push_back(curve.discount(today_ + d));
}

PricingContext::PricingContext(const Market& market, const Book& book, Interpolation interpolation)
    : market_(&market),
      curve_(market.today, market.quotes, interpolation),
      discounts_(curve_.curve(), book.last_date()) {
    if (market.vols.size() == 0) throw InputError("the market has no swaption vols");
}

double book_value(const Book& book, const PricingContext& context) {
    ValueView view(context);
    double total = 0.0;
    for (const CompiledTrade& t : book.compiled()) total += trade_value(book, t, view);
    return total;
}

double cash_between(const Book& book, const PricingContext& context, const Market& next) {
    const Date today = context.market().today;
    ValueView view(context);
    double cash = 0.0;
    for (const CompiledTrade& t : book.compiled()) {
        if (t.kind == Kind::Swaption) {
            if (t.expiry == today) cash += trade_value(book, t, view);
            continue;
        }
        for (const Coupon& c : book.coupons(t)) {
            if (c.end <= today || c.end > next.today) continue;
            const double floating = next.sonia.growth(c.start, c.end) - 1.0;
            cash += t.sign * c.notional * (floating - t.rate * c.accrual);
        }
    }
    return cash;
}

}  // namespace sbr
