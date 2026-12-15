#include "hyd/locator.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <numeric>
#include <set>
#include <tuple>

#include "hyd/generator.hpp"
#include "hyd/simulation.hpp"

namespace hyd {
namespace {

/// Building signatures takes a moment under sanitizers, so every test shares one library.
class LocatorTest : public testing::Test {
  protected:
    static void SetUpTestSuite() {
        net_ = new Network(make_town({.columns = 6, .rows = 5}));
        solver_ = new HydraulicSolver(*net_);
        std::vector<std::size_t> sites;
        for (std::size_t n = 0; n < net_->nodes.size(); n += 4) {
            if (!net_->nodes[n].fixed_head()) sites.push_back(n);
        }
        library_ = new SignatureLibrary(
            build_signatures(*solver_, sites, {.noise_samples = 300, .threads = 4}));
    }
    static void TearDownTestSuite() {
        delete library_;
        delete solver_;
        delete net_;
    }
    static Network* net_;
    static HydraulicSolver* solver_;
    static SignatureLibrary* library_;
};
Network* LocatorTest::net_ = nullptr;
HydraulicSolver* LocatorTest::solver_ = nullptr;
SignatureLibrary* LocatorTest::library_ = nullptr;

TEST(Cholesky, ReproducesTheMatrixAndRejectsIndefiniteOnes) {
    Matrix a(3, 3);
    a.values = {4, 2, 1, 2, 5, 3, 1, 3, 6};
    const auto lower = cholesky(a);
    for (std::size_t i = 0; i < 3; ++i) {
        for (std::size_t j = 0; j < 3; ++j) {
            double sum = 0.0;
            for (std::size_t k = 0; k < 3; ++k) sum += lower(i, k) * lower(j, k);
            EXPECT_NEAR(sum, a(i, j), 1e-12);
        }
    }
    a(2, 2) = 0.1;
    EXPECT_THROW(std::ignore = cholesky(a), std::domain_error);
}

TEST_F(LocatorTest, SignaturesAreDropsThatGrowWithTheHole) {
    EXPECT_EQ(library_->unconverged, 0U);
    const auto& small = library_->drops.front();
    const auto& large = library_->drops.back();
    double small_total = 0.0;
    double large_total = 0.0;
    for (std::size_t i = 0; i < small.values.size(); ++i) {
        EXPECT_GE(small.values[i], -0.02) << "a burst never raises pressure noticeably";
        small_total += small.values[i];
        large_total += large.values[i];
    }
    EXPECT_GT(large_total, 4.0 * small_total);
}

TEST_F(LocatorTest, LoggersAreDistinctAndEachOneAddsInformation) {
    const auto chosen = place_loggers(*library_, 10);
    EXPECT_EQ(std::set(chosen.begin(), chosen.end()).size(), 10U);
    const auto fewer = place_loggers(*library_, 4);
    EXPECT_TRUE(std::equal(fewer.begin(), fewer.end(), chosen.begin())) << "greedy is nested";
    EXPECT_THROW(std::ignore = place_loggers(*library_, 10'000), std::invalid_argument);
}

TEST_F(LocatorTest, FindsACleanBurstWhereItIs) {
    const auto loggers = place_loggers(*library_, 16);
    const BurstLocator locator(*library_, loggers);
    const auto truth = *net_->find_node("D0017");
    auto conditions = Conditions::from(*net_, library_->options.demand_factor);
    conditions.leak[truth] += orifice_coefficient(0.062);
    const auto state = solver_->solve(conditions);
    std::vector<double> drop;
    for (const auto i : loggers) {
        drop.push_back(library_->usual_head[i] - state.head[library_->sites[i]]);
    }
    const auto found = locator.locate(drop);
    EXPECT_TRUE(found.detected);
    EXPECT_NE(std::ranges::find(found.search_area, truth), found.search_area.end());
    EXPECT_NEAR(found.hole_size, 0.062, 0.012);
    EXPECT_NEAR(std::accumulate(found.probability.begin(), found.probability.end(), 0.0), 1.0,
                1e-9);
}

TEST_F(LocatorTest, OrdinaryNightsRarelyRaiseTheAlarm) {
    const auto loggers = place_loggers(*library_, 12);
    const BurstLocator locator(*library_, loggers);
    Rng rng(987);
    int alarms = 0;
    for (int night = 0; night < 200; ++night) {
        const auto state = solver_->solve(random_night(*net_, library_->options, rng));
        std::vector<double> drop;
        for (const auto i : loggers) {
            drop.push_back(library_->usual_head[i] - state.head[library_->sites[i]] +
                           library_->options.logger_noise * rng.normal());
        }
        alarms += locator.locate(drop).detected ? 1 : 0;
    }
    EXPECT_LE(alarms, 8) << "the alarm is set for about 2 in 200";
}

TEST_F(LocatorTest, SearchAreasHoldTheBurstAboutAsOftenAsTheyClaim) {
    const BurstLocator locator(*library_, place_loggers(*library_, 14));
    const auto result = run_trials(*solver_, *library_, locator, 200, 5);
    EXPECT_GT(result.detected, 0.6);
    EXPECT_GT(result.covered, 0.83);
    EXPECT_LT(result.median_error, result.median_baseline);
}

TEST_F(LocatorTest, HugeReadingsDoNotUnderflowToNothing) {
    const BurstLocator locator(*library_, place_loggers(*library_, 6));
    const auto found = locator.locate(std::vector<double>(6, 80.0));
    EXPECT_TRUE(found.detected);
    EXPECT_TRUE(std::isfinite(found.hole_size));
    EXPECT_NEAR(std::accumulate(found.probability.begin(), found.probability.end(), 0.0), 1.0,
                1e-9);
}

TEST_F(LocatorTest, RejectsBadArguments) {
    EXPECT_THROW(BurstLocator(*library_, {}), std::invalid_argument);
    const BurstLocator locator(*library_, {0, 1});
    EXPECT_THROW(std::ignore = locator.locate(std::vector{1.0}), std::invalid_argument);
    EXPECT_THROW(std::ignore = build_signatures(*solver_, {1}, {.hole_sizes = {0.05, 0.02}}),
                 std::invalid_argument);
}

}  // namespace
}  // namespace hyd
