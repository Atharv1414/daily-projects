#include "cat/simulation.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <stdexcept>
#include <utility>

namespace cat {

namespace {

const Portfolio& checked(const Portfolio& portfolio, std::uint32_t cell_count) {
    for (const auto& loc : portfolio.locations) {
        if (loc.cell >= cell_count) throw std::invalid_argument("location off the grid");
    }
    return portfolio;
}

std::vector<double> event_rates(const EventCatalogue& catalogue) {
    std::vector<double> rates;
    rates.reserve(catalogue.events().size());
    for (const auto& e : catalogue.events()) rates.push_back(e.annual_rate);
    return rates;
}

void fnv(std::uint64_t& h, double value) noexcept {
    std::uint64_t bits = std::bit_cast<std::uint64_t>(value);
    for (int i = 0; i < 8; ++i) {
        h ^= bits & 0xFFU;
        h *= 0x100000001B3ULL;
        bits >>= 8U;
    }
}

}  // namespace

std::uint64_t YearLossTable::checksum() const noexcept {
    std::uint64_t h = 0xCBF29CE484222325ULL;
    for (const auto& y : years) {
        fnv(h, static_cast<double>(y.events));
        fnv(h, y.gross_aggregate);
        fnv(h, y.gross_max_occurrence);
        fnv(h, y.net_aggregate);
        fnv(h, y.net_max_occurrence);
        fnv(h, y.reinstatement_premium);
    }
    for (const double v : layer_recovery) fnv(h, v);
    return h;
}

Engine::Engine(const Portfolio& portfolio, const EventCatalogue& catalogue,
               std::uint32_t cell_count, VulnerabilityModel vulnerability, Programme programme)
    : portfolio_(portfolio),
      catalogue_(catalogue),
      index_(checked(portfolio, cell_count).locations, cell_count),
      vulnerability_(std::move(vulnerability)),
      programme_(std::move(programme)) {
    if (catalogue.events().empty()) throw std::invalid_argument("event catalogue is empty");
    const auto rates = event_rates(catalogue);
    event_picker_ = AliasTable(rates);
}

double Engine::event_gross(std::uint32_t event, Rng* rng, double* ground_up,
                           double event_damage_sigma) const {
    const Event& e = catalogue_.events()[event];
    double factor = 1.0;
    if (rng != nullptr && event_damage_sigma > 0.0) {
        const double s = event_damage_sigma;
        factor = std::exp(s * sample_normal(*rng) - 0.5 * s * s);
    }
    double gross = 0.0;
    double gu_total = 0.0;
    for (const FootprintCell& fc : catalogue_.footprint(e)) {
        for (const std::uint32_t li : index_.in_cell(fc.cell)) {
            const Location& loc = portfolio_.locations[li];
            const double depth = static_cast<double>(fc.depth_m) - loc.floor_height_m;
            if (depth <= 0.0) continue;
            double b = vulnerability_.mean_damage(loc, Coverage::Buildings, e.peril, depth);
            double c = vulnerability_.mean_damage(loc, Coverage::Contents, e.peril, depth);
            if (rng != nullptr) {
                b = std::min(0.98, b * factor);
                c = std::min(0.98, c * factor);
                b = VulnerabilityModel::sample_damage(*rng, b);
                c = VulnerabilityModel::sample_damage(*rng, c);
            }
            const double gu = b * loc.buildings_si + c * loc.contents_si;
            gu_total += gu;
            gross += apply_policy(gu, loc);
        }
    }
    if (ground_up != nullptr) *ground_up = gu_total;
    return gross;
}

std::vector<EventLoss> Engine::event_loss_table(ThreadPool& pool) const {
    const auto events = catalogue_.events();
    std::vector<EventLoss> table(events.size());
    parallel_for(pool, events.size(), 16, [&](std::size_t begin, std::size_t end) {
        for (std::size_t i = begin; i < end; ++i) {
            const auto id = static_cast<std::uint32_t>(i);
            EventLoss row;
            row.event = id;
            row.annual_rate = events[i].annual_rate;
            row.gross = event_gross(id, nullptr, &row.ground_up);
            for (const auto& fc : catalogue_.footprint(events[i])) {
                row.properties += static_cast<std::uint32_t>(index_.in_cell(fc.cell).size());
            }
            table[i] = row;
        }
    });
    return table;
}

void Engine::simulate_year(const SimulationConfig& config, std::uint64_t year,
                           std::span<const double> mean_gross, YearLossTable& out) const {
    Rng rng = Rng::for_stream(config.seed, year);
    const double mean_events = event_picker_.total_weight();
    const std::uint32_t n = config.frequency == FrequencyModel::Poisson
                                ? sample_poisson(rng, mean_events)
                                : sample_negative_binomial(rng, mean_events, config.dispersion);

    // Occurrences happen on a day of the year; order matters once reinstatements run out.
    struct Occurrence {
        double day;
        std::uint32_t event;
    };
    std::vector<Occurrence> occurrences(n);
    for (auto& o : occurrences) {
        o.event = event_picker_.sample(rng);
        o.day = 365.0 * rng.uniform();
    }
    std::sort(occurrences.begin(), occurrences.end(),
              [](const Occurrence& a, const Occurrence& b) { return a.day < b.day; });

    const std::size_t layers = programme_.layers.size();
    std::vector<LayerState> state(layers);
    YearRecord record;
    record.events = n;
    auto& by_peril = out.gross_by_peril[year];
    for (const auto& o : occurrences) {
        const double gross = config.secondary_uncertainty
                                 ? event_gross(o.event, &rng, nullptr, config.event_damage_sigma)
                                 : mean_gross[o.event];
        if (gross <= 0.0) continue;
        const double retained = gross * (1.0 - programme_.quota_share);
        double recovered = 0.0;
        for (std::size_t l = 0; l < layers; ++l) {
            recovered += recover(programme_.layers[l], state[l], retained);
        }
        const double net = retained - recovered;
        record.gross_aggregate += gross;
        record.gross_max_occurrence = std::max(record.gross_max_occurrence, gross);
        record.net_aggregate += net;
        record.net_max_occurrence = std::max(record.net_max_occurrence, net);
        by_peril[static_cast<std::size_t>(catalogue_.events()[o.event].peril)] += gross;
    }
    for (std::size_t l = 0; l < layers; ++l) {
        out.layer_recovery[year * layers + l] = state[l].recovered;
        record.reinstatement_premium += state[l].reinstatement_premium;
    }
    out.years[year] = record;
}

YearLossTable Engine::simulate(const SimulationConfig& config, ThreadPool& pool) const {
    if (config.years == 0) throw std::invalid_argument("simulate at least one year");
    if (!(config.event_damage_sigma >= 0.0) || config.event_damage_sigma > 2.0) {
        throw std::invalid_argument("event damage sigma must be in [0, 2]");
    }
    if (config.frequency == FrequencyModel::NegativeBinomial && !(config.dispersion > 0.0)) {
        throw std::invalid_argument("dispersion must be positive");
    }
    std::vector<double> mean_gross;
    if (!config.secondary_uncertainty) {
        for (const auto& row : event_loss_table(pool)) mean_gross.push_back(row.gross);
    }
    const auto years = static_cast<std::size_t>(config.years);
    YearLossTable out;
    out.years.resize(years);
    out.layer_count = programme_.layers.size();
    out.layer_recovery.assign(years * out.layer_count, 0.0);
    out.gross_by_peril.assign(years, {});
    parallel_for(pool, years, config.years_per_task, [&](std::size_t begin, std::size_t end) {
        for (std::size_t y = begin; y < end; ++y) simulate_year(config, y, mean_gross, out);
    });
    return out;
}

}  // namespace cat
