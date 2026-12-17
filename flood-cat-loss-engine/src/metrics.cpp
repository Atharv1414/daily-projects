#include "cat/metrics.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <numeric>
#include <stdexcept>

namespace cat {

namespace {

std::size_t tail_count(std::size_t n, double t) {
    if (!(t >= 1.0)) throw std::invalid_argument("return period must be at least 1 year");
    const double k = std::ceil(static_cast<double>(n) / t);
    return std::clamp<std::size_t>(static_cast<std::size_t>(k), 1, n);
}

double mean(std::span<const double> v) {
    return v.empty() ? 0.0
                     : std::accumulate(v.begin(), v.end(), 0.0) / static_cast<double>(v.size());
}

}  // namespace

std::vector<double> sorted_descending(std::vector<double> values) {
    std::sort(values.begin(), values.end(), std::greater<>());
    return values;
}

double loss_at_return_period(std::span<const double> sorted, double t) {
    if (sorted.empty()) return 0.0;
    return sorted[tail_count(sorted.size(), t) - 1];
}

double tail_value_at_risk(std::span<const double> sorted, double t) {
    if (sorted.empty()) return 0.0;
    return mean(sorted.first(tail_count(sorted.size(), t)));
}

LossSummary summarise(const YearLossTable& ylt, Basis basis,
                      std::span<const double> return_periods) {
    const std::size_t n = ylt.years.size();
    std::vector<double> agg(n);
    std::vector<double> occ(n);
    for (std::size_t i = 0; i < n; ++i) {
        const auto& y = ylt.years[i];
        agg[i] = basis == Basis::Gross ? y.gross_aggregate : y.net_aggregate;
        occ[i] = basis == Basis::Gross ? y.gross_max_occurrence : y.net_max_occurrence;
    }
    LossSummary s;
    s.aal = mean(agg);
    double ss = 0.0;
    for (const double v : agg) ss += (v - s.aal) * (v - s.aal);
    s.sd = n > 1 ? std::sqrt(ss / static_cast<double>(n - 1)) : 0.0;
    s.aal_se = n > 0 ? s.sd / std::sqrt(static_cast<double>(n)) : 0.0;
    agg = sorted_descending(std::move(agg));
    occ = sorted_descending(std::move(occ));
    for (const double t : return_periods) {
        s.points.push_back({t, loss_at_return_period(occ, t), loss_at_return_period(agg, t),
                            tail_value_at_risk(agg, t)});
    }
    return s;
}

std::vector<LayerSummary> summarise_layers(const YearLossTable& ylt, const Programme& programme) {
    std::vector<LayerSummary> out;
    const double n = static_cast<double>(ylt.years.size());
    for (std::size_t l = 0; l < programme.layers.size(); ++l) {
        const Layer& layer = programme.layers[l];
        LayerSummary s;
        s.name = layer.name;
        s.premium = layer.premium();
        double total = 0.0;
        double attached = 0.0;
        double exhausted = 0.0;
        double reinstatement = 0.0;
        for (std::size_t y = 0; y < ylt.years.size(); ++y) {
            const double r = ylt.layer(y, l);
            total += r;
            if (r > 0.0) attached += 1.0;
            if (r >= layer.aggregate_limit() * (1.0 - 1e-12)) exhausted += 1.0;
            const double reinstatable = layer.limit * static_cast<double>(layer.reinstatements);
            reinstatement += std::min(r, reinstatable) / layer.limit * layer.premium() *
                             layer.reinstatement_rate;
        }
        s.expected_loss = total / n;
        s.attach_probability = attached / n;
        s.exhaust_probability = exhausted / n;
        s.expected_reinstatement = reinstatement / n;
        s.loss_on_line = s.expected_loss / layer.limit;
        const double income = s.premium + s.expected_reinstatement;
        s.loss_ratio = income > 0.0 ? s.expected_loss / income : 0.0;
        out.push_back(s);
    }
    return out;
}

double analytic_aal(std::span<const EventLoss> elt) noexcept {
    double total = 0.0;
    for (const auto& row : elt) total += row.annual_rate * row.gross;
    return total;
}

Estimate batched_oep(const YearLossTable& ylt, double t, std::size_t batches) {
    const std::size_t n = ylt.years.size();
    if (batches < 2 || n / batches < static_cast<std::size_t>(std::ceil(t))) {
        throw std::invalid_argument("each batch needs at least T years");
    }
    const std::size_t per = n / batches;
    std::vector<double> estimates;
    for (std::size_t b = 0; b < batches; ++b) {
        std::vector<double> occ;
        occ.reserve(per);
        for (std::size_t i = b * per; i < (b + 1) * per; ++i) {
            occ.push_back(ylt.years[i].gross_max_occurrence);
        }
        estimates.push_back(loss_at_return_period(sorted_descending(std::move(occ)), t));
    }
    Estimate e;
    e.mean = mean(estimates);
    double ss = 0.0;
    for (const double v : estimates) ss += (v - e.mean) * (v - e.mean);
    const auto k = static_cast<double>(batches);
    e.se = std::sqrt(ss / (k - 1.0)) / std::sqrt(k);
    return e;
}

}  // namespace cat
