#include "sbr/market.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <numbers>
#include <random>
#include <string>
#include <utility>

#include "sbr/errors.hpp"

namespace sbr {

SoniaIndex::SoniaIndex(Date first, const std::vector<double>& rates) : first_(first) {
    if (!LondonCalendar::instance().is_business_day(first)) {
        throw InputError("SONIA history must start on a business day");
    }
    daily_.push_back(1.0);
    for (const double rate : rates) append(rate);
}

void SoniaIndex::append(double rate) {
    if (!std::isfinite(rate) || std::abs(rate) > 1.0) throw InputError("SONIA fixing out of range");
    // A Friday fixing earns three days' simple interest, compounded into the index on Monday.
    const Date from = known_to();
    const Date to = LondonCalendar::instance().following(from + 1);
    const double opening = daily_.back();
    for (Date d = from + 1; d < to; d = d + 1) {
        daily_.push_back(opening * (1.0 + rate * year_fraction(from, d)));
    }
    daily_.push_back(opening * (1.0 + rate * year_fraction(from, to)));
}

Date SoniaIndex::known_to() const {
    return first_ + (static_cast<std::int32_t>(daily_.size()) - 1);
}

double SoniaIndex::level(Date d) const {
    if (daily_.empty() || d < first_ || d > known_to()) {
        throw InputError("no SONIA fixing covers " + d.iso());
    }
    return daily_[static_cast<std::size_t>(d - first_)];
}

double SoniaIndex::growth(Date from, Date to) const { return level(to) / level(from); }

SoniaIndex SoniaIndex::extended(double rate) const {
    SoniaIndex next = *this;
    next.append(rate);
    return next;
}

namespace {

void check_axis(const std::vector<double>& axis, const char* name) {
    if (axis.empty()) throw InputError(std::string("empty vol grid axis: ") + name);
    for (std::size_t i = 0; i < axis.size(); ++i) {
        if (!(axis[i] > (i == 0 ? 0.0 : axis[i - 1]))) {
            throw InputError(std::string("vol grid axis must increase: ") + name);
        }
    }
}

struct Bracket {
    std::size_t low;
    std::size_t high;
    double weight_high;
};

Bracket bracket(const std::vector<double>& axis, double x) {
    if (x <= axis.front()) return {0, 0, 0.0};
    if (x >= axis.back()) return {axis.size() - 1, axis.size() - 1, 0.0};
    const auto high =
        static_cast<std::size_t>(std::upper_bound(axis.begin(), axis.end(), x) - axis.begin());
    return {high - 1, high, (x - axis[high - 1]) / (axis[high] - axis[high - 1])};
}

}  // namespace

VolGrid::VolGrid(std::vector<double> expiries, std::vector<double> lengths,
                 std::vector<double> vols)
    : expiries_(std::move(expiries)), lengths_(std::move(lengths)), vols_(std::move(vols)) {
    check_axis(expiries_, "expiry");
    check_axis(lengths_, "swap length");
    if (vols_.size() != expiries_.size() * lengths_.size()) {
        throw InputError("vol grid needs one vol per expiry and swap length");
    }
    for (const double vol : vols_) {
        if (!(vol > 0.0) || vol > 0.1) throw InputError("normal vol out of range");
    }
}

std::array<VolGrid::Corner, 4> VolGrid::corners(double expiry, double length) const {
    const Bracket e = bracket(expiries_, expiry);
    const Bracket l = bracket(lengths_, length);
    const std::size_t width = lengths_.size();
    return {{{e.low * width + l.low, (1.0 - e.weight_high) * (1.0 - l.weight_high)},
             {e.low * width + l.high, (1.0 - e.weight_high) * l.weight_high},
             {e.high * width + l.low, e.weight_high * (1.0 - l.weight_high)},
             {e.high * width + l.high, e.weight_high * l.weight_high}}};
}

Market sample_market(Date today) {
    const auto& calendar = LondonCalendar::instance();
    if (!calendar.is_business_day(today)) throw InputError("the valuation day must be a weekday");

    Market market;
    market.today = today;
    const std::vector<std::pair<const char*, double>> levels = {
        {"1W", 3.722}, {"1M", 3.705},  {"2M", 3.668},  {"3M", 3.631}, {"6M", 3.552},
        {"9M", 3.489}, {"1Y", 3.447},  {"18M", 3.41},  {"2Y", 3.405}, {"3Y", 3.438},
        {"4Y", 3.492}, {"5Y", 3.553},  {"6Y", 3.617},  {"7Y", 3.681}, {"8Y", 3.744},
        {"9Y", 3.805}, {"10Y", 3.863}, {"12Y", 3.968}, {"15Y", 4.09}, {"20Y", 4.21},
        {"25Y", 4.25}, {"30Y", 4.247}, {"40Y", 4.172}, {"50Y", 4.081}};
    for (const auto& [tenor, percent] : levels) {
        market.quotes.push_back({Tenor::parse(tenor), percent / 100.0});
    }

    const std::vector<double> expiries = {0.25, 0.5, 1, 2, 5, 10, 20};
    const std::vector<double> lengths = {1, 2, 5, 10, 20, 30};
    std::vector<double> vols;
    for (const double e : expiries) {
        for (const double l : lengths) {
            const double bp = 66.0 + 22.0 * std::exp(-std::abs(std::log(e / 1.5)) / 1.4) -
                              5.0 * std::log(l) * std::exp(-e / 12.0) - 0.35 * e;
            vols.push_back(std::round(bp * 10.0) / 1e5);
        }
    }
    market.vols = VolGrid(expiries, lengths, std::move(vols));

    // Two years of fixings, stepping down a quarter point at a time to today's level.
    const Date first = calendar.following(today - 760);
    std::vector<double> fixings;
    for (Date d = first; d < today; d = calendar.following(d + 1)) {
        const int cuts_to_come = (today - d) / 125;
        fixings.push_back(0.0373 + 0.0025 * cuts_to_come);
    }
    market.sonia = SoniaIndex(first, fixings);
    return market;
}

std::vector<MarketMove> sample_history(const Market& market, std::size_t days, std::uint64_t seed) {
    // Uniforms straight from the engine and Box-Muller by hand: the standard distributions give
    // different numbers in different standard libraries.
    std::mt19937_64 engine(seed);
    const auto uniform = [&engine] {
        return (static_cast<double>(engine() >> 11) + 0.5) * 0x1.0p-53;
    };
    const auto normal = [&uniform] {
        const double radius = std::sqrt(-2.0 * std::log(uniform()));
        return radius * std::cos(2.0 * std::numbers::pi * uniform());
    };
    constexpr double kBp = 1e-4;

    std::vector<double> years;
    for (const OisQuote& q : market.quotes) {
        years.push_back(year_fraction(market.today, q.tenor.after(market.today)));
    }
    std::vector<MarketMove> history(days);
    for (MarketMove& move : history) {
        // Student t with 4 degrees of freedom, scaled to unit variance: quiet days and shocks.
        double chi2 = 0.0;
        for (int k = 0; k < 4; ++k) chi2 += std::pow(normal(), 2);
        const double shock = std::sqrt(4.0 / chi2) / std::sqrt(2.0);
        const double level = 5.2 * shock * normal();
        const double slope = 2.6 * shock * normal();
        const double curve = 1.4 * shock * normal();
        for (const double t : years) {
            const double front = 1.0 - std::exp(-t / 1.5);  // very short rates hardly move
            const double tilt = 1.0 - 2.0 * std::exp(-t / 9.0);
            const double hump = 4.0 * (t / 6.0) * std::exp(1.0 - t / 6.0) / 3.0 - 0.5;
            const double bp = front * (level + slope * tilt + curve * hump) + 0.25 * normal();
            move.quotes.push_back(bp * kBp);
        }
        const double vol_shock = 0.9 * (shock - 0.8) + 0.8 * normal();
        for (const double expiry : market.vols.expiries()) {
            for (std::size_t l = 0; l < market.vols.lengths().size(); ++l) {
                const double bp = vol_shock / std::sqrt(1.0 + expiry / 2.0) + 0.12 * normal();
                move.vols.push_back(bp * kBp);
            }
        }
    }
    return history;
}

Market shifted(const Market& market, const MarketMove& move) {
    if (move.quotes.size() != market.quotes.size() || move.vols.size() != market.vols.size()) {
        throw InputError("the move does not match the market");
    }
    Market next = market;
    for (std::size_t i = 0; i < next.quotes.size(); ++i) next.quotes[i].rate += move.quotes[i];
    for (std::size_t i = 0; i < next.vols.size(); ++i) {
        next.vols.set(i, std::max(1e-4, market.vols.vols()[i] + move.vols[i]));
    }
    return next;
}

}  // namespace sbr
