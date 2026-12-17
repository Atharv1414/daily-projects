#include "cat/simulation.hpp"

#include <gtest/gtest.h>

#include <cmath>
#include <vector>

#include "cat/metrics.hpp"
#include "cat/region.hpp"

namespace {

// Two cells, three homes, two events: small enough to check by hand.
struct TinyWorld {
    cat::Portfolio portfolio;
    cat::EventCatalogue catalogue;

    TinyWorld() {
        auto home = [](std::uint32_t id, std::uint32_t cell, double floor) {
            cat::Location l;
            l.id = id;
            l.cell = cell;
            l.buildings_si = 200'000;
            l.contents_si = 50'000;
            l.floor_height_m = floor;
            l.deductible = 0;
            l.limit = 1e9;
            return l;
        };
        portfolio.locations = {home(0, 0, 0.2), home(1, 0, 0.5), home(2, 1, 0.2)};
        const std::vector<cat::FootprintCell> both{{0, 0.8F}, {1, 0.5F}};
        const std::vector<cat::FootprintCell> one{{1, 1.4F}};
        catalogue.add({0, cat::Peril::River, 0, 20, 0.4, 0, 0}, both);
        catalogue.add({0, cat::Peril::River, 1, 100, 0.1, 0, 0}, one);
    }

    [[nodiscard]] cat::Engine engine(cat::Programme p = {}) const {
        return {portfolio, catalogue, 2, cat::VulnerabilityModel{}, std::move(p)};
    }
};

double hand_loss(const cat::VulnerabilityModel& m, const cat::Location& l, double depth) {
    return m.mean_damage(l, cat::Coverage::Buildings, cat::Peril::River, depth) * l.buildings_si +
           m.mean_damage(l, cat::Coverage::Contents, cat::Peril::River, depth) * l.contents_si;
}

cat::Region small_region() {
    cat::RegionConfig cfg;
    cfg.locations = 4000;
    cfg.river_events_per_reach = 40;
    cfg.surface_events_per_town = 15;
    cfg.coastal_events_per_segment = 20;
    return cat::generate_region(cfg);
}

}  // namespace

TEST(Engine, MeanDamageEventLossMatchesAHandCalculation) {
    const TinyWorld w;
    const auto engine = w.engine();
    const cat::VulnerabilityModel m;
    const auto& l = w.portfolio.locations;
    const double expected = hand_loss(m, l[0], 0.8F - 0.2) + hand_loss(m, l[1], 0.8F - 0.5) +
                            hand_loss(m, l[2], 0.5F - 0.2);
    double ground_up = 0.0;
    EXPECT_NEAR(engine.event_gross(0, nullptr, &ground_up), expected, 1e-6);
    EXPECT_NEAR(ground_up, expected, 1e-6);  // no excesses in this book
}

TEST(Engine, WaterBelowTheFloorDoesNoDamage) {
    TinyWorld w;
    for (auto& l : w.portfolio.locations) l.floor_height_m = 2.0;
    EXPECT_DOUBLE_EQ(w.engine().event_gross(0, nullptr), 0.0);
}

TEST(Engine, SimulatedAalConvergesToTheAnalyticValue) {
    const TinyWorld w;
    const auto engine = w.engine();
    cat::ThreadPool pool(4);
    const double analytic = cat::analytic_aal(engine.event_loss_table(pool));
    cat::SimulationConfig cfg;
    cfg.years = 200'000;
    cfg.secondary_uncertainty = false;
    const auto ylt = engine.simulate(cfg, pool);
    const auto s = cat::summarise(ylt, cat::Basis::Gross, std::vector<double>{});
    EXPECT_NEAR(s.aal, analytic, 4.0 * s.aal_se);
}

TEST(Engine, SecondaryUncertaintyKeepsTheMeanButWidensTheSpread) {
    const TinyWorld w;
    const auto engine = w.engine();
    cat::ThreadPool pool(4);
    cat::SimulationConfig cfg;
    cfg.years = 200'000;
    cfg.secondary_uncertainty = false;
    const auto flat =
        cat::summarise(engine.simulate(cfg, pool), cat::Basis::Gross, std::vector<double>{});
    cfg.secondary_uncertainty = true;
    const auto spread =
        cat::summarise(engine.simulate(cfg, pool), cat::Basis::Gross, std::vector<double>{});
    // Damage ratios are capped at 98%, so the mean can only drift down a little.
    EXPECT_NEAR(spread.aal, flat.aal, 0.03 * flat.aal);
    EXPECT_GT(spread.sd, flat.sd);
}

TEST(Engine, ResultsDoNotDependOnTheNumberOfThreads) {
    const auto region = small_region();
    const cat::Engine engine(region.portfolio, region.catalogue, region.grid.cell_count(),
                             cat::VulnerabilityModel{}, cat::default_programme());
    cat::SimulationConfig cfg;
    cfg.years = 3000;
    cfg.years_per_task = 17;  // ragged chunks on purpose
    cat::ThreadPool one(1);
    cat::ThreadPool four(4);
    const auto a = engine.simulate(cfg, one);
    const auto b = engine.simulate(cfg, four);
    EXPECT_EQ(a.checksum(), b.checksum());
    cfg.seed += 1;
    EXPECT_NE(engine.simulate(cfg, four).checksum(), a.checksum());
}

TEST(Engine, NetEqualsRetainedMinusLayerRecoveriesEveryYear) {
    const auto region = small_region();
    auto programme = cat::default_programme();
    for (auto& l : programme.layers) {  // shrink the tower to this small book
        l.retention /= 20;
        l.limit /= 20;
    }
    const cat::Engine engine(region.portfolio, region.catalogue, region.grid.cell_count(),
                             cat::VulnerabilityModel{}, programme);
    cat::ThreadPool pool(4);
    cat::SimulationConfig cfg;
    cfg.years = 5000;
    const auto ylt = engine.simulate(cfg, pool);
    double recovered_any = 0.0;
    for (std::size_t y = 0; y < ylt.years.size(); ++y) {
        double recovered = 0.0;
        for (std::size_t l = 0; l < ylt.layer_count; ++l) {
            const double r = ylt.layer(y, l);
            ASSERT_LE(r, programme.layers[l].aggregate_limit() * (1 + 1e-12));
            recovered += r;
        }
        recovered_any += recovered;
        const auto& row = ylt.years[y];
        const double retained = row.gross_aggregate * (1.0 - programme.quota_share);
        ASSERT_NEAR(row.net_aggregate, retained - recovered, 1e-6 * (1.0 + retained));
        ASSERT_LE(row.net_max_occurrence, row.gross_max_occurrence + 1e-9);
        ASSERT_LE(row.gross_max_occurrence, row.gross_aggregate + 1e-9);
        double by_peril = 0.0;
        for (const double p : ylt.gross_by_peril[y]) by_peril += p;
        ASSERT_NEAR(by_peril, row.gross_aggregate, 1e-6 * (1.0 + row.gross_aggregate));
    }
    EXPECT_GT(recovered_any, 0.0);
}

TEST(Engine, ClusteredYearsKeepTheEventRateButSpreadIt) {
    const TinyWorld w;
    const auto engine = w.engine();
    cat::ThreadPool pool(2);
    cat::SimulationConfig cfg;
    cfg.years = 100'000;
    cfg.secondary_uncertainty = false;
    auto stats = [&](const cat::YearLossTable& ylt) {
        double s = 0;
        double sq = 0;
        for (const auto& y : ylt.years) {
            s += y.events;
            sq += static_cast<double>(y.events) * y.events;
        }
        const double n = static_cast<double>(ylt.years.size());
        return std::pair{s / n, sq / n - (s / n) * (s / n)};
    };
    const auto [mp, vp] = stats(engine.simulate(cfg, pool));
    cfg.frequency = cat::FrequencyModel::NegativeBinomial;
    cfg.dispersion = 0.5;
    const auto [mc, vc] = stats(engine.simulate(cfg, pool));
    EXPECT_NEAR(mp, 0.5, 0.01);
    EXPECT_NEAR(mc, 0.5, 0.01);
    EXPECT_NEAR(vc, 0.5 + 0.25 / 0.5, 0.05);
    EXPECT_GT(vc, vp * 1.5);
}

TEST(Engine, RejectsBadInputs) {
    const TinyWorld w;
    cat::EventCatalogue empty;
    EXPECT_THROW(cat::Engine(w.portfolio, empty, 2, cat::VulnerabilityModel{}, {}),
                 std::invalid_argument);
    EXPECT_THROW(cat::Engine(w.portfolio, w.catalogue, 1, cat::VulnerabilityModel{}, {}),
                 std::invalid_argument);  // a home in cell 1 of a 1-cell grid
    const auto engine = w.engine();
    cat::ThreadPool pool(1);
    cat::SimulationConfig cfg;
    cfg.years = 0;
    EXPECT_THROW((void)engine.simulate(cfg, pool), std::invalid_argument);
    cfg.years = 10;
    cfg.event_damage_sigma = -1;
    EXPECT_THROW((void)engine.simulate(cfg, pool), std::invalid_argument);
}
