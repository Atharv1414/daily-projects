#include "cat/hazard.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <map>
#include <vector>

#include "cat/region.hpp"

TEST(Rates, ExceedanceFrequencyOfEachSeverityIsOneOverItsReturnPeriod) {
    const std::vector<double> rps{2.0, 10.0, 50.0, 200.0, 1000.0};
    const auto rates = cat::rates_from_return_periods(rps);
    for (std::size_t i = 0; i < rps.size(); ++i) {
        double exceed = 0.0;
        for (std::size_t j = i; j < rps.size(); ++j) exceed += rates[j];
        EXPECT_NEAR(exceed, 1.0 / rps[i], 1e-15);
    }
}

TEST(Rates, RejectUnsortedOrNonPositiveReturnPeriods) {
    EXPECT_THROW((void)cat::rates_from_return_periods(std::vector<double>{10, 5}),
                 std::invalid_argument);
    EXPECT_THROW((void)cat::rates_from_return_periods(std::vector<double>{0, 5}),
                 std::invalid_argument);
    EXPECT_THROW((void)cat::rates_from_return_periods(std::vector<double>{5, 5}),
                 std::invalid_argument);
}

TEST(WaterLevel, RisesWithReturnPeriodAndRiverStaysInBanksAtOneInTwo) {
    for (const auto p : {cat::Peril::River, cat::Peril::Coastal, cat::Peril::SurfaceWater}) {
        EXPECT_LT(cat::water_level_m(p, 10), cat::water_level_m(p, 100));
        EXPECT_LT(cat::water_level_m(p, 100), cat::water_level_m(p, 1000));
    }
    EXPECT_NEAR(cat::water_level_m(cat::Peril::River, 2.0), 0.0, 1e-12);
}

namespace {

cat::Grid one_cell(float ground, float defence) {
    cat::Grid g;
    g.width = 1;
    g.height = 1;
    g.ground_above_water_m = {ground};
    g.reach = {0};
    g.defence_rp = {defence};
    g.coastal = {0};
    return g;
}

}  // namespace

TEST(CellDepth, DefencesHoldBelowTheirStandardThenOvertopGradually) {
    const auto open = one_cell(0.5F, 0.0F);
    const auto walled = one_cell(0.5F, 100.0F);
    EXPECT_GT(cat::cell_depth_m(open, 0, cat::Peril::River, 50), 0.0);
    EXPECT_EQ(cat::cell_depth_m(walled, 0, cat::Peril::River, 50), 0.0);
    const double just_over = cat::cell_depth_m(walled, 0, cat::Peril::River, 110);
    const double far_over = cat::cell_depth_m(walled, 0, cat::Peril::River, 1000);
    EXPECT_GT(just_over, 0.0);
    EXPECT_LT(just_over, cat::cell_depth_m(open, 0, cat::Peril::River, 110));
    EXPECT_GT(far_over, just_over);
    EXPECT_LE(far_over, cat::cell_depth_m(open, 0, cat::Peril::River, 1000));
}

TEST(CellDepth, SurfaceWaterIgnoresRiverDefences) {
    const auto walled = one_cell(0.5F, 200.0F);
    EXPECT_GT(cat::cell_depth_m(walled, 0, cat::Peril::SurfaceWater, 100), 0.0);
}

TEST(Catalogue, KeepsFootprintsSeparateInOneFlatArray) {
    cat::EventCatalogue c;
    const std::vector<cat::FootprintCell> a{{1, 0.5F}, {2, 0.7F}};
    const std::vector<cat::FootprintCell> b{{9, 1.2F}};
    c.add({0, cat::Peril::River, 0, 10, 0.1, 0, 0}, a);
    c.add({0, cat::Peril::Coastal, 0, 50, 0.02, 0, 0}, b);
    ASSERT_EQ(c.events().size(), 2U);
    EXPECT_EQ(c.events()[1].id, 1U);
    EXPECT_EQ(c.footprint(c.events()[0]).size(), 2U);
    EXPECT_EQ(c.footprint(c.events()[1])[0].cell, 9U);
    EXPECT_NEAR(c.total_rate(), 0.12, 1e-15);
    EXPECT_THROW(c.add({0, cat::Peril::River, 0, 10, -1.0, 0, 0}, a), std::invalid_argument);
}

TEST(Region, GenerationIsDeterministicAndRatesMatchSources) {
    cat::RegionConfig cfg;
    cfg.locations = 2000;
    const auto a = cat::generate_region(cfg);
    const auto b = cat::generate_region(cfg);
    ASSERT_EQ(a.portfolio.locations.size(), 2000U);
    EXPECT_EQ(a.catalogue.footprint_cells(), b.catalogue.footprint_cells());
    EXPECT_DOUBLE_EQ(a.portfolio.total_sum_insured(), b.portfolio.total_sum_insured());
    // Each source's rates add up to 1 / (its mildest event's return period).
    std::map<std::pair<int, int>, std::pair<double, double>> by_source;  // rate, min RP
    for (const auto& e : a.catalogue.events()) {
        auto& [rate, min_rp] = by_source[{static_cast<int>(e.peril), e.source}];
        rate += e.annual_rate;
        min_rp = min_rp == 0.0 ? e.return_period : std::min(min_rp, e.return_period);
    }
    EXPECT_EQ(by_source.size(), 12U + 9U + 3U);
    for (const auto& [key, v] : by_source) EXPECT_NEAR(v.first, 1.0 / v.second, 1e-12);
    for (const auto& loc : a.portfolio.locations) {
        ASSERT_EQ(cat::validate(loc, a.grid.cell_count()), "");
    }
}
