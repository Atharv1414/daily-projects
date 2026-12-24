#include "sbr/risk.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <numeric>

#include "sbr/errors.hpp"
#include "sbr/parallel.hpp"

namespace sbr {
namespace {

constexpr double kBp = 1e-4;
constexpr std::size_t kChunk = 512;

/// One chunk of trades: its value, and the adjoints of every discount factor and vol it used.
struct Partial {
    double value = 0.0;
    std::vector<double> by_day;
    std::vector<double> by_vol;
};

Partial sweep(const Book& book, const PricingContext& context, std::size_t begin, std::size_t end) {
    Partial partial;
    partial.by_day.assign(context.discounts().days(), 0.0);
    partial.by_vol.assign(context.market().vols.size(), 0.0);
    Tape tape;
    const Tape::Scope recording(tape);
    AdjointView view(context, tape);
    for (std::size_t i = begin; i < end; ++i) {
        tape.rewind();
        const Var value = trade_value(book, book.compiled()[i], view);
        tape.backward(value);
        view.collect(partial.by_day, partial.by_vol);
        partial.value += value.value();
    }
    return partial;
}

/// Carries risk from the discount factor of each day back to the curve's knots.
std::vector<double> to_knots(const PricingContext& context, const std::vector<double>& by_day) {
    Tape tape;
    const Tape::Scope recording(tape);
    const CalibratedCurve& fitted = context.curve();
    std::vector<Var> knots;
    for (const double y : fitted.knot_values()) knots.push_back(tape.input(y));
    const Date today = context.market().today;
    const Curve<Var> curve(today, fitted.knot_times(), knots, fitted.curve().interpolation());
    Var weighted(0.0);
    for (std::size_t day = 1; day < by_day.size(); ++day) {
        if (by_day[day] == 0.0) continue;
        weighted += curve.discount(today + static_cast<std::int32_t>(day)) * by_day[day];
    }
    tape.backward(weighted);
    std::vector<double> risk;
    for (const Var& knot : knots) risk.push_back(tape.adjoint(knot));
    return risk;
}

double value_at(const Book& book, const Market& market, Interpolation interpolation) {
    return book_value(book, PricingContext(market, book, interpolation));
}

double dot(const std::vector<double>& a, const std::vector<double>& b) {
    if (a.size() != b.size()) throw InputError("the move does not match the risk report");
    return std::inner_product(a.begin(), a.end(), b.begin(), 0.0);
}

double bilinear(const std::vector<double>& left, const Matrix& m,
                const std::vector<double>& right) {
    if (left.size() != m.rows() || right.size() != m.cols()) {
        throw InputError("the move does not match the risk report");
    }
    double total = 0.0;
    for (std::size_t i = 0; i < m.rows(); ++i) {
        for (std::size_t j = 0; j < m.cols(); ++j) total += left[i] * m(i, j) * right[j];
    }
    return total;
}

}  // namespace

double RiskReport::total_delta() const { return std::accumulate(delta.begin(), delta.end(), 0.0); }
double RiskReport::total_vega() const { return std::accumulate(vega.begin(), vega.end(), 0.0); }

RiskReport adjoint_risk(const Book& book, const Market& market, const RiskConfig& config) {
    const PricingContext context(market, book, config.interpolation);
    const std::size_t chunks = (book.size() + kChunk - 1) / kChunk;
    std::vector<Partial> partials(chunks);
    parallel_for(chunks, config.threads, [&](std::size_t c) {
        partials[c] = sweep(book, context, c * kChunk, std::min(book.size(), (c + 1) * kChunk));
    });

    // Added in chunk order, not finishing order, so rounding never depends on the threads.
    RiskReport report;
    std::vector<double> by_day(context.discounts().days(), 0.0);
    report.vega.assign(market.vols.size(), 0.0);
    for (const Partial& p : partials) {
        report.value += p.value;
        std::ranges::transform(by_day, p.by_day, by_day.begin(), std::plus<>{});
        std::ranges::transform(report.vega, p.by_vol, report.vega.begin(), std::plus<>{});
    }
    report.delta = context.curve().quote_risk(to_knots(context, by_day));
    for (double& d : report.delta) d *= kBp;
    for (double& v : report.vega) v *= kBp;
    return report;
}

RiskReport bumped_risk(const Book& book, const Market& market, const RiskConfig& config,
                       double bump) {
    const std::size_t quotes = market.quotes.size();
    const std::size_t inputs = quotes + market.vols.size();
    std::vector<double> slopes(inputs);
    RiskReport report;
    report.value = value_at(book, market, config.interpolation);
    parallel_for(inputs, config.threads, [&](std::size_t i) {
        const auto moved = [&](double by) {
            Market m = market;
            if (i < quotes) {
                m.quotes[i].rate += by;
            } else {
                m.vols.set(i - quotes, m.vols.vols()[i - quotes] + by);
            }
            return value_at(book, m, config.interpolation);
        };
        slopes[i] = (moved(bump) - moved(-bump)) / (2.0 * bump) * kBp;
    });
    const auto split = slopes.begin() + static_cast<std::ptrdiff_t>(quotes);
    report.delta.assign(slopes.begin(), split);
    report.vega.assign(split, slopes.end());
    return report;
}

Curvature curvature(const Book& book, const Market& market, const RiskConfig& config, double bump) {
    const std::size_t n = market.quotes.size();
    Curvature result{Matrix(n, n), Matrix(n, market.vols.size())};
    const double per_bp = kBp / (2.0 * bump);
    for (std::size_t i = 0; i < n; ++i) {
        Market up = market;
        Market down = market;
        up.quotes[i].rate += bump;
        down.quotes[i].rate -= bump;
        const RiskReport high = adjoint_risk(book, up, config);
        const RiskReport low = adjoint_risk(book, down, config);
        for (std::size_t j = 0; j < n; ++j) {
            result.gamma(i, j) = (high.delta[j] - low.delta[j]) * per_bp;
        }
        for (std::size_t j = 0; j < market.vols.size(); ++j) {
            result.vanna(i, j) = (high.vega[j] - low.vega[j]) * per_bp;
        }
    }
    return result;
}

double Taylor::delta_pnl(const MarketMove& move) const {
    return dot(first.delta, move.quotes) / kBp;
}

double Taylor::gamma_pnl(const MarketMove& move) const {
    return 0.5 * bilinear(move.quotes, second.gamma, move.quotes) / (kBp * kBp);
}

double Taylor::vanna_pnl(const MarketMove& move) const {
    return bilinear(move.quotes, second.vanna, move.vols) / (kBp * kBp);
}

double Taylor::vega_pnl(const MarketMove& move) const { return dot(first.vega, move.vols) / kBp; }

Taylor expand(const Book& book, const Market& market, const RiskConfig& config) {
    return {adjoint_risk(book, market, config), curvature(book, market, config)};
}

std::vector<double> hedge_notionals(const RiskReport& risk, const CalibratedCurve& curve) {
    // A par swap has risk to its own quote only: its annuity. So the hedge is a division, not a
    // system of equations.
    std::vector<double> notionals;
    for (std::size_t i = 0; i < risk.delta.size(); ++i) {
        notionals.push_back(-risk.delta[i] / (curve.annuities().at(i) * kBp));
    }
    return notionals;
}

PnlExplain explain(const Book& book, const Market& today, const Market& next,
                   const RiskConfig& config) {
    if (next.today != LondonCalendar::instance().following(today.today + 1)) {
        throw InputError("P&L explain needs the next business day");
    }
    if (next.sonia.known_to() < next.today) throw InputError("the latest SONIA fixing is missing");
    // The same quotes a day later: the step that isolates the passing of time.
    Market rolled = next;
    rolled.quotes = today.quotes;
    rolled.vols = today.vols;
    MarketMove move;
    for (std::size_t i = 0; i < today.quotes.size(); ++i) {
        move.quotes.push_back(next.quotes.at(i).rate - today.quotes[i].rate);
    }
    for (std::size_t i = 0; i < today.vols.size(); ++i) {
        move.vols.push_back(next.vols.vols().at(i) - today.vols.vols()[i]);
    }

    const PricingContext context(today, book, config.interpolation);
    const double opening = book_value(book, context);
    const Taylor taylor = expand(book, rolled, config);
    PnlExplain result;
    result.cash = cash_between(book, context, next);
    result.carry = taylor.first.value + result.cash - opening;
    result.actual = value_at(book, next, config.interpolation) + result.cash - opening;
    result.delta = taylor.delta_pnl(move);
    result.gamma = taylor.gamma_pnl(move);
    result.vega = taylor.vega_pnl(move);
    result.vanna = taylor.vanna_pnl(move);
    return result;
}

ScenarioResult run_scenarios(const Book& book, const Market& market,
                             const std::vector<MarketMove>& moves, const Taylor& taylor,
                             const RiskConfig& config) {
    ScenarioResult result;
    result.full.resize(moves.size());
    parallel_for(moves.size(), config.threads, [&](std::size_t i) {
        result.full[i] =
            value_at(book, shifted(market, moves[i]), config.interpolation) - taylor.first.value;
    });
    for (const MarketMove& move : moves) {
        const double first = taylor.delta_pnl(move) + taylor.vega_pnl(move);
        result.delta_only.push_back(first);
        result.second_order.push_back(first + taylor.gamma_pnl(move) + taylor.vanna_pnl(move));
    }
    return result;
}

TailRisk tail_risk(std::vector<double> pnl) {
    if (pnl.empty()) throw InputError("tail risk needs at least one scenario");
    std::ranges::sort(pnl);
    const auto count = static_cast<double>(pnl.size());
    TailRisk risk;
    const auto exceeded = static_cast<std::size_t>(std::floor(0.01 * count + 1e-9));
    risk.var_99 = -pnl[std::min(exceeded, pnl.size() - 1)];
    // 2.5% of 500 days is 12.5 of them, so the thirteenth counts by half.
    const double tail = std::max(1.0, 0.025 * count);
    double taken = 0.0;
    double sum = 0.0;
    for (std::size_t i = 0; taken < tail; ++i) {
        const double weight = std::min(1.0, tail - taken);
        sum += weight * pnl[i];
        taken += weight;
    }
    risk.es_975 = -sum / tail;
    return risk;
}

}  // namespace sbr
