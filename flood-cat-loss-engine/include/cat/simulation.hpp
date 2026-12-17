#pragma once

#include <array>
#include <cstdint>
#include <span>
#include <vector>

#include "cat/distributions.hpp"
#include "cat/exposure.hpp"
#include "cat/hazard.hpp"
#include "cat/reinsurance.hpp"
#include "cat/thread_pool.hpp"
#include "cat/vulnerability.hpp"

namespace cat {

enum class FrequencyModel : std::uint8_t { Poisson, NegativeBinomial };

struct SimulationConfig {
    std::uint64_t years = 50'000;
    std::uint64_t seed = 42;
    FrequencyModel frequency = FrequencyModel::Poisson;
    double dispersion = 2.0;  ///< negative binomial k: smaller = more clustered years
    bool secondary_uncertainty = true;
    /// Spread of an event-wide damage multiplier (lognormal, mean 1). Independent damage
    /// draws average out over thousands of homes; this shared part does not: how long the
    /// water stayed, how dirty it was, how stretched the repair trade was.
    double event_damage_sigma = 0.30;
    std::size_t years_per_task = 128;
};

/// One row of the event loss table: an event's loss with every property at its mean damage.
struct EventLoss {
    std::uint32_t event = 0;
    double annual_rate = 0.0;
    double ground_up = 0.0;
    double gross = 0.0;  ///< after policy excesses and limits
    std::uint32_t properties = 0;
};

/// One simulated year.
struct YearRecord {
    std::uint32_t events = 0;
    double gross_aggregate = 0.0;
    double gross_max_occurrence = 0.0;
    double net_aggregate = 0.0;
    double net_max_occurrence = 0.0;
    double reinstatement_premium = 0.0;
};

/// The year loss table: every simulated year, plus per-layer and per-peril breakdowns.
struct YearLossTable {
    std::vector<YearRecord> years;
    std::size_t layer_count = 0;
    std::vector<double> layer_recovery;  ///< years × layers, row-major
    std::vector<std::array<double, kPerilCount>> gross_by_peril;

    [[nodiscard]] double layer(std::size_t year, std::size_t layer_index) const noexcept {
        return layer_recovery[year * layer_count + layer_index];
    }
    /// FNV-1a over every number's bits: equal hashes mean identical results.
    [[nodiscard]] std::uint64_t checksum() const noexcept;
};

/// The catastrophe model: hazard footprint → properties hit → damage → policy terms →
/// occurrence and annual losses → reinsurance, for many simulated years.
class Engine {
  public:
    Engine(const Portfolio& portfolio, const EventCatalogue& catalogue, std::uint32_t cell_count,
           VulnerabilityModel vulnerability, Programme programme);

    /// Insured loss of one event. With an rng, each property's damage is drawn around the
    /// curve (secondary uncertainty); without one, every property takes the mean.
    [[nodiscard]] double event_gross(std::uint32_t event, Rng* rng, double* ground_up = nullptr,
                                     double event_damage_sigma = 0.0) const;

    /// Mean-damage loss of every event, computed in parallel.
    [[nodiscard]] std::vector<EventLoss> event_loss_table(ThreadPool& pool) const;

    /// The year loss table. Results are identical for any thread count: each year draws
    /// from its own random stream and writes only its own row.
    [[nodiscard]] YearLossTable simulate(const SimulationConfig& config, ThreadPool& pool) const;

    [[nodiscard]] const Programme& programme() const noexcept { return programme_; }
    [[nodiscard]] const EventCatalogue& catalogue() const noexcept { return catalogue_; }

  private:
    void simulate_year(const SimulationConfig& config, std::uint64_t year,
                       std::span<const double> mean_gross, YearLossTable& out) const;

    const Portfolio& portfolio_;
    const EventCatalogue& catalogue_;
    CellIndex index_;
    VulnerabilityModel vulnerability_;
    Programme programme_;
    AliasTable event_picker_;
};

}  // namespace cat
