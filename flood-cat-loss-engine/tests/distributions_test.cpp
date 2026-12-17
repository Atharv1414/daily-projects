#include "cat/distributions.hpp"

#include <gtest/gtest.h>

#include <cmath>
#include <vector>

namespace {

struct Moments {
    double mean = 0.0;
    double variance = 0.0;
};

template <typename Draw>
Moments moments(int n, Draw draw) {
    double sum = 0.0;
    double sq = 0.0;
    for (int i = 0; i < n; ++i) {
        const double x = draw();
        sum += x;
        sq += x * x;
    }
    const double m = sum / n;
    return {m, sq / n - m * m};
}

}  // namespace

TEST(Rng, SameStreamSameNumbersDifferentStreamDifferentNumbers) {
    cat::Rng a = cat::Rng::for_stream(7, 3);
    cat::Rng b = cat::Rng::for_stream(7, 3);
    cat::Rng c = cat::Rng::for_stream(7, 4);
    for (int i = 0; i < 100; ++i) EXPECT_EQ(a.next(), b.next());
    EXPECT_NE(cat::Rng::for_stream(7, 3).next(), c.next());
}

TEST(Rng, UniformStaysInRangeAndBelowIsUnbiased) {
    cat::Rng rng(1);
    std::vector<int> counts(7, 0);
    for (int i = 0; i < 70'000; ++i) {
        const double u = rng.uniform();
        ASSERT_GE(u, 0.0);
        ASSERT_LT(u, 1.0);
        ++counts[static_cast<std::size_t>(rng.below(7))];
    }
    for (const int c : counts) EXPECT_NEAR(c, 10'000, 400);
}

class PoissonMean : public ::testing::TestWithParam<double> {};

TEST_P(PoissonMean, MeanAndVarianceMatchLambda) {
    const double lambda = GetParam();
    cat::Rng rng(99);
    const auto m =
        moments(200'000, [&] { return static_cast<double>(cat::sample_poisson(rng, lambda)); });
    EXPECT_NEAR(m.mean, lambda, 4.0 * std::sqrt(lambda / 200'000.0) + 1e-9);
    EXPECT_NEAR(m.variance / lambda, 1.0, 0.03);
}

// Both branches: Knuth's method below 30 and PTRS above.
INSTANTIATE_TEST_SUITE_P(Branches, PoissonMean, ::testing::Values(0.3, 7.9, 29.0, 45.0, 400.0));

TEST(Poisson, ZeroMeanIsAlwaysZeroAndNegativeIsRejected) {
    cat::Rng rng(1);
    EXPECT_EQ(cat::sample_poisson(rng, 0.0), 0U);
    EXPECT_THROW((void)cat::sample_poisson(rng, -1.0), std::invalid_argument);
}

TEST(NegativeBinomial, SameMeanButOverDispersed) {
    cat::Rng rng(5);
    const double mean = 7.9;
    const double k = 2.0;
    const auto m = moments(
        200'000, [&] { return static_cast<double>(cat::sample_negative_binomial(rng, mean, k)); });
    EXPECT_NEAR(m.mean, mean, 0.05);
    EXPECT_NEAR(m.variance, mean + mean * mean / k, 1.0);
}

TEST(Gamma, MeanEqualsShapeIncludingShapeBelowOne) {
    for (const double shape : {0.4, 1.0, 3.5}) {
        cat::Rng rng(11);
        const auto m = moments(100'000, [&] { return cat::sample_gamma(rng, shape); });
        EXPECT_NEAR(m.mean, shape, 0.02 * shape + 0.01) << shape;
        EXPECT_NEAR(m.variance, shape, 0.05 * shape + 0.01) << shape;
    }
}

TEST(Beta, FromMeanAndCovReproducesBoth) {
    const auto p = cat::beta_from_mean_cov(0.2, 0.5);
    ASSERT_FALSE(p.degenerate());
    cat::Rng rng(3);
    const auto m = moments(200'000, [&] { return cat::sample_beta(rng, p.a, p.b); });
    EXPECT_NEAR(m.mean, 0.2, 0.002);
    EXPECT_NEAR(std::sqrt(m.variance) / m.mean, 0.5, 0.01);
}

TEST(Beta, CertainDamageAndImpossibleSpreadAreHandled) {
    EXPECT_TRUE(cat::beta_from_mean_cov(0.0, 0.5).degenerate());
    EXPECT_TRUE(cat::beta_from_mean_cov(1.0, 0.5).degenerate());
    EXPECT_TRUE(cat::beta_from_mean_cov(0.3, 0.0).degenerate());
    // A cov wider than a Bernoulli allows is capped, not turned into NaN.
    const auto p = cat::beta_from_mean_cov(0.9, 3.0);
    EXPECT_FALSE(p.degenerate());
    EXPECT_NEAR(p.a / (p.a + p.b), 0.9, 1e-12);
}

TEST(AliasTable, DrawsInProportionToWeight) {
    const std::vector<double> w{1.0, 0.0, 3.0, 6.0};
    const cat::AliasTable table(w);
    EXPECT_DOUBLE_EQ(table.total_weight(), 10.0);
    cat::Rng rng(8);
    std::vector<int> counts(4, 0);
    for (int i = 0; i < 100'000; ++i) ++counts[table.sample(rng)];
    EXPECT_NEAR(counts[0], 10'000, 400);
    EXPECT_EQ(counts[1], 0);
    EXPECT_NEAR(counts[2], 30'000, 600);
    EXPECT_NEAR(counts[3], 60'000, 600);
}

TEST(AliasTable, RejectsBadWeights) {
    EXPECT_THROW(cat::AliasTable(std::vector<double>{}), std::invalid_argument);
    EXPECT_THROW(cat::AliasTable(std::vector<double>{0.0, 0.0}), std::invalid_argument);
    EXPECT_THROW(cat::AliasTable(std::vector<double>{1.0, -1.0}), std::invalid_argument);
}
