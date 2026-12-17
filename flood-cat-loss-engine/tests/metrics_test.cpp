#include "cat/metrics.hpp"

#include <gtest/gtest.h>

#include <cmath>
#include <numeric>
#include <vector>

namespace {

std::vector<double> one_to(int n) {
    std::vector<double> v(static_cast<std::size_t>(n));
    std::iota(v.begin(), v.end(), 1.0);
    return cat::sorted_descending(v);
}

cat::YearLossTable table_from(const std::vector<double>& gross, std::size_t layers = 0) {
    cat::YearLossTable t;
    t.layer_count = layers;
    for (const double g : gross) {
        cat::YearRecord r;
        r.events = g > 0 ? 1U : 0U;
        r.gross_aggregate = g;
        r.gross_max_occurrence = g;
        r.net_aggregate = g / 2;
        r.net_max_occurrence = g / 2;
        t.years.push_back(r);
    }
    t.layer_recovery.assign(gross.size() * layers, 0.0);
    t.gross_by_peril.assign(gross.size(), {});
    return t;
}

}  // namespace

TEST(ReturnPeriod, PicksTheRightRankAndTvarAveragesTheTail) {
    const auto v = one_to(1000);
    EXPECT_DOUBLE_EQ(cat::loss_at_return_period(v, 100), 991.0);  // 10th largest
    EXPECT_DOUBLE_EQ(cat::loss_at_return_period(v, 1), 1.0);
    EXPECT_DOUBLE_EQ(cat::loss_at_return_period(v, 5000), 1000.0);  // beyond the data: max
    EXPECT_DOUBLE_EQ(cat::tail_value_at_risk(v, 100), 995.5);
    EXPECT_THROW((void)cat::loss_at_return_period(v, 0.5), std::invalid_argument);
    EXPECT_DOUBLE_EQ(cat::loss_at_return_period(std::vector<double>{}, 10), 0.0);
}

TEST(Summary, AalStandardErrorAndBasisAreRight) {
    std::vector<double> gross(1000, 0.0);
    gross[0] = 1000.0;  // one loss of 1000 in 1000 years
    const auto t = table_from(gross);
    const std::vector<double> rps{1000.0, 2.0};
    const auto g = cat::summarise(t, cat::Basis::Gross, rps);
    EXPECT_DOUBLE_EQ(g.aal, 1.0);
    EXPECT_NEAR(g.sd, std::sqrt((999.0 * 1.0 + 999.0 * 999.0) / 999.0), 1e-9);
    EXPECT_DOUBLE_EQ(g.points[0].oep, 1000.0);
    EXPECT_DOUBLE_EQ(g.points[1].aep, 0.0);
    const auto n = cat::summarise(t, cat::Basis::Net, rps);
    EXPECT_DOUBLE_EQ(n.aal, 0.5);
}

TEST(LayerSummary, CountsAttachmentExhaustionAndReinstatementPremium) {
    cat::Programme p;
    p.layers = {{"L", 10.0, 10.0, 1, 0.1, 1.0}};  // premium 1, aggregate limit 20
    auto t = table_from(std::vector<double>(10, 0.0), 1);
    t.layer_recovery[0] = 20.0;  // exhausted
    t.layer_recovery[1] = 5.0;   // half a limit used
    const auto s = cat::summarise_layers(t, p);
    ASSERT_EQ(s.size(), 1U);
    EXPECT_DOUBLE_EQ(s[0].expected_loss, 2.5);
    EXPECT_DOUBLE_EQ(s[0].attach_probability, 0.2);
    EXPECT_DOUBLE_EQ(s[0].exhaust_probability, 0.1);
    // Reinstated amounts: 10 (capped at one limit) and 5 → premium 1.0 and 0.5 over 10 years.
    EXPECT_DOUBLE_EQ(s[0].expected_reinstatement, 0.15);
    EXPECT_DOUBLE_EQ(s[0].loss_on_line, 0.25);
}

TEST(AnalyticAal, IsRateTimesLoss) {
    const std::vector<cat::EventLoss> elt{{0, 0.1, 0, 1000.0, 1}, {1, 0.01, 0, 50'000.0, 1}};
    EXPECT_DOUBLE_EQ(cat::analytic_aal(elt), 100.0 + 500.0);
}

TEST(BatchedOep, GivesAStandardErrorAndRefusesTooFewYears) {
    std::vector<double> gross(4000);
    std::iota(gross.begin(), gross.end(), 0.0);
    const auto t = table_from(gross);
    const auto e = cat::batched_oep(t, 100, 4);
    EXPECT_GT(e.mean, 0.0);
    EXPECT_GT(e.se, 0.0);
    EXPECT_THROW((void)cat::batched_oep(t, 2000, 4), std::invalid_argument);
    EXPECT_THROW((void)cat::batched_oep(t, 10, 1), std::invalid_argument);
}
