#include "cat/reinsurance.hpp"

#include <gtest/gtest.h>

#include <sstream>

TEST(Policy, ExcessComesOffFirstAndLimitCapsThePayment) {
    cat::Location loc;
    loc.deductible = 250;
    loc.limit = 300'000;
    EXPECT_DOUBLE_EQ(cat::apply_policy(100, loc), 0.0);
    EXPECT_DOUBLE_EQ(cat::apply_policy(250, loc), 0.0);
    EXPECT_DOUBLE_EQ(cat::apply_policy(10'250, loc), 10'000.0);
    EXPECT_DOUBLE_EQ(cat::apply_policy(1e6, loc), 300'000.0);
}

namespace {
cat::Layer layer_10_xs_5(int reinstatements) {
    return {"test", 5e6, 10e6, reinstatements, 0.2, 1.0};
}
}  // namespace

TEST(Layer, PaysOnlyTheSliceBetweenRetentionAndLimit) {
    const auto layer = layer_10_xs_5(1);
    cat::LayerState s;
    EXPECT_DOUBLE_EQ(cat::recover(layer, s, 4e6), 0.0);
    EXPECT_DOUBLE_EQ(cat::recover(layer, s, 9e6), 4e6);
    cat::LayerState t;
    EXPECT_DOUBLE_EQ(cat::recover(layer, t, 40e6), 10e6);
}

TEST(Layer, AggregateLimitRunsOutAfterReinstatements) {
    const auto layer = layer_10_xs_5(1);  // two limits a year in total
    cat::LayerState s;
    EXPECT_DOUBLE_EQ(cat::recover(layer, s, 50e6), 10e6);
    EXPECT_DOUBLE_EQ(cat::recover(layer, s, 50e6), 10e6);
    EXPECT_DOUBLE_EQ(cat::recover(layer, s, 50e6), 0.0);  // exhausted
    EXPECT_DOUBLE_EQ(s.recovered, 20e6);
}

TEST(Layer, ReinstatementPremiumIsProRataAndStopsAtTheLastLimit) {
    const auto layer = layer_10_xs_5(1);  // upfront premium 2m
    cat::LayerState s;
    (void)cat::recover(layer, s, 10e6);  // recovers 5m: half a limit reinstated
    EXPECT_DOUBLE_EQ(s.reinstatement_premium, 1e6);
    (void)cat::recover(layer, s, 50e6);  // another 10m, but only 5m more is reinstatable
    EXPECT_DOUBLE_EQ(s.reinstatement_premium, 2e6);
    const auto none = layer_10_xs_5(0);
    cat::LayerState u;
    (void)cat::recover(none, u, 50e6);
    EXPECT_DOUBLE_EQ(u.reinstatement_premium, 0.0);
}

TEST(Programme, ParsesKeywordsLayersAndSortsByRetention) {
    std::istringstream in(
        "name Test Mutual 2027   # comment\n"
        "quota_share 0.25\n"
        "layer name=Upper retention=30e6 limit=20e6 reinstatements=0 rol=0.03\n"
        "\n"
        "layer name=Lower retention=10e6 limit=20e6 reinstatements=2 rol=0.15\n");
    const auto r = cat::read_programme(in);
    ASSERT_TRUE(r.ok()) << r.error().message;
    const auto& p = r.value();
    EXPECT_EQ(p.name, "Test Mutual 2027   ");
    EXPECT_DOUBLE_EQ(p.quota_share, 0.25);
    ASSERT_EQ(p.layers.size(), 2U);
    EXPECT_EQ(p.layers[0].name, "Lower");
    EXPECT_EQ(p.layers[0].reinstatements, 2);
    EXPECT_DOUBLE_EQ(p.upfront_premium(), 20e6 * 0.15 + 20e6 * 0.03);
}

class ProgrammeErrors : public ::testing::TestWithParam<std::pair<const char*, const char*>> {};

TEST_P(ProgrammeErrors, AreReportedWithTheLine) {
    std::istringstream in(std::string("name ok\n") + GetParam().first + "\n");
    const auto r = cat::read_programme(in);
    ASSERT_FALSE(r.ok());
    EXPECT_NE(r.error().message.find("line 2"), std::string::npos) << r.error().message;
    EXPECT_NE(r.error().message.find(GetParam().second), std::string::npos) << r.error().message;
}

INSTANTIATE_TEST_SUITE_P(
    Lines, ProgrammeErrors,
    ::testing::Values(std::pair{"quota_share 1.5", "quota_share"},
                      std::pair{"layer retention=1e6", "needs retention and limit"},
                      std::pair{"layer retention=1e6 limit=big", "needs a number"},
                      std::pair{"layer retention=1e6 limit=2e6 colour=red", "unknown layer key"},
                      std::pair{"layer retention=1e6 limit=2e6 reinstatements=1.5", "whole number"},
                      std::pair{"layer retention=1e6 limit=2e6 rol=2", "rol"},
                      std::pair{"retrocession yes", "unknown keyword"}),
    [](const auto& param_info) { return "case" + std::to_string(param_info.index); });

TEST(Programme, RejectsOverlappingLayers) {
    std::istringstream in(
        "layer name=A retention=10e6 limit=20e6\n"
        "layer name=B retention=25e6 limit=20e6\n");
    const auto r = cat::read_programme(in);
    ASSERT_FALSE(r.ok());
    EXPECT_NE(r.error().message.find("overlaps"), std::string::npos);
}

TEST(Programme, DefaultTowerIsContiguous) {
    const auto p = cat::default_programme();
    ASSERT_FALSE(p.layers.empty());
    for (std::size_t i = 1; i < p.layers.size(); ++i) {
        EXPECT_DOUBLE_EQ(p.layers[i].retention, p.layers[i - 1].retention + p.layers[i - 1].limit);
    }
}
