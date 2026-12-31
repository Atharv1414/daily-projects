/// The durability model. A simulation nobody checks is just a number generator, so
/// the Monte Carlo is held against the closed form and against the obvious
/// orderings: more parity is safer, slower repair is riskier.

#include "vault/durability.hpp"

#include <gtest/gtest.h>

#include <cmath>
#include <vector>

namespace {

constexpr std::uint64_t kSeed = 20261231;

TEST(Durability, OverheadMatchesTheScheme) {
    EXPECT_DOUBLE_EQ((vault::Scheme{"8+4", 8, 4}.overhead()), 1.5);
    EXPECT_DOUBLE_EQ((vault::Scheme{"16+4", 16, 4}.overhead()), 1.25);
    EXPECT_DOUBLE_EQ(vault::Scheme::replication(3).overhead(), 3.0);
    EXPECT_EQ(vault::Scheme::replication(3).k, 1U);
    EXPECT_EQ(vault::Scheme::replication(3).m, 2U);
    EXPECT_EQ(vault::Scheme::replication(3).name, "3x replication");
}

TEST(Durability, SimulationIsReproducible) {
    const vault::Scheme scheme{"8+4", 8, 4};
    const vault::DurabilityParams params{0.05, 72.0};
    const auto a = vault::simulate_durability(scheme, params, 200'000, kSeed, 1);
    const auto b = vault::simulate_durability(scheme, params, 200'000, kSeed, 4);
    EXPECT_EQ(a.loss_events, b.loss_events) << "the result must not depend on thread count";
    EXPECT_EQ(a.iterations, 200'000U);
}

TEST(Durability, MoreParityIsAlwaysSafer) {
    // Deliberately brutal numbers (60% annual failure rate, a four-month repair
    // window) so that losses are frequent enough to measure in 200,000 draws; the
    // ordering they show is the point, not the rate itself.
    const vault::DurabilityParams params{0.6, 2920.0};
    double previous = 1.0;
    for (std::size_t m = 1; m <= 4; ++m) {
        const auto estimate =
            vault::simulate_durability(vault::Scheme{"8+m", 8, m}, params, 200'000, kSeed, 2);
        ASSERT_GT(estimate.loss_events, 100U) << "m = " << m << " needs more draws";
        EXPECT_LT(estimate.stripe_loss_probability, previous) << "m = " << m;
        previous = estimate.stripe_loss_probability;
    }
}

TEST(Durability, SlowerRepairIsRiskier) {
    const vault::Scheme scheme{"8+4", 8, 4};
    const auto fast =
        vault::simulate_durability(scheme, vault::DurabilityParams{0.1, 24.0}, 200'000, kSeed, 2);
    const auto slow =
        vault::simulate_durability(scheme, vault::DurabilityParams{0.1, 720.0}, 200'000, kSeed, 2);
    EXPECT_LT(fast.stripe_loss_probability, slow.stripe_loss_probability);
}

TEST(Durability, WiderStripesOfEqualParityAreRiskier) {
    // 16+4 stores fewer bytes than 8+4 but has more disks that can fail, so it is
    // the less durable of the two: the trade-off this project is about.
    const vault::DurabilityParams params{0.6, 2920.0};
    const auto narrow =
        vault::simulate_durability(vault::Scheme{"8+4", 8, 4}, params, 200'000, kSeed, 2);
    const auto wide =
        vault::simulate_durability(vault::Scheme{"16+4", 16, 4}, params, 200'000, kSeed, 2);
    ASSERT_GT(narrow.loss_events, 100U);
    EXPECT_LT(wide.overhead, narrow.overhead + 1e-9);
    EXPECT_GT(wide.stripe_loss_probability, narrow.stripe_loss_probability);
}

TEST(Durability, MonteCarloAgreesWithTheClosedForm) {
    // With a wide repair window the loss probability is big enough to measure in a
    // few hundred thousand draws, so the two methods can be compared directly.
    const std::vector<vault::Scheme> schemes{{"4+2", 4, 2}, {"8+2", 8, 2}, {"6+3", 6, 3}};
    const vault::DurabilityParams params{0.2, 1460.0};
    for (const auto& scheme : schemes) {
        const auto estimate = vault::simulate_durability(scheme, params, 400'000, kSeed, 2);
        const double closed_form = vault::analytic_stripe_loss(scheme, params);
        ASSERT_GT(estimate.loss_events, 50U) << scheme.name << " needs more draws to compare";
        const double ratio = estimate.stripe_loss_probability / closed_form;
        EXPECT_GT(ratio, 0.5) << scheme.name;
        EXPECT_LT(ratio, 2.0) << scheme.name;
    }
}

TEST(Durability, ClosedFormIsOrderedAndBounded) {
    const vault::DurabilityParams params{0.02, 12.0};
    const double two = vault::analytic_stripe_loss(vault::Scheme{"8+2", 8, 2}, params);
    const double four = vault::analytic_stripe_loss(vault::Scheme{"8+4", 8, 4}, params);
    EXPECT_GT(two, four);
    EXPECT_GT(four, 0.0);
    EXPECT_LT(two, 1.0);
    EXPECT_DOUBLE_EQ(vault::analytic_stripe_loss(vault::Scheme{"no parity", 8, 0}, params), 1.0);

    // Each extra parity shard lowers the closed-form risk, at realistic rates where
    // the rare-event approximation holds rather than saturating at one.
    double previous = 1.0;
    for (std::size_t m = 1; m <= 4; ++m) {
        const double risk = vault::analytic_stripe_loss(vault::Scheme{"8+m", 8, m}, params);
        EXPECT_LT(risk, previous) << "m = " << m;
        previous = risk;
    }
}

TEST(Durability, ReplicationIsDearerThanAnErasureCodeOfEqualSafety) {
    const vault::DurabilityParams params{0.05, 48.0};
    const auto triple =
        vault::simulate_durability(vault::Scheme::replication(3), params, 1'000'000, kSeed, 2);
    const auto coded =
        vault::simulate_durability(vault::Scheme{"8+4", 8, 4}, params, 1'000'000, kSeed, 2);
    EXPECT_DOUBLE_EQ(triple.overhead, 3.0);
    EXPECT_DOUBLE_EQ(coded.overhead, 1.5);
    EXPECT_LE(coded.stripe_loss_probability, triple.stripe_loss_probability)
        << "8+4 should be at least as safe as three copies, at half the cost";
}

TEST(Durability, NoParityLosesEverythingAndZeroDrawsReturnNothing) {
    const vault::DurabilityParams params{0.05, 48.0};
    const auto none =
        vault::simulate_durability(vault::Scheme{"bare", 8, 0}, params, 1000, kSeed, 1);
    EXPECT_DOUBLE_EQ(none.stripe_loss_probability, 1.0);
    const auto empty = vault::simulate_durability(vault::Scheme{"8+4", 8, 4}, params, 0, kSeed, 1);
    EXPECT_EQ(empty.iterations, 0U);
    EXPECT_DOUBLE_EQ(empty.stripe_loss_probability, 0.0);
}

TEST(Durability, RepairsAreCountedAndNinesFollowTheProbability) {
    const auto estimate = vault::simulate_durability(
        vault::Scheme{"8+4", 8, 4}, vault::DurabilityParams{0.1, 168.0}, 200'000, kSeed, 2);
    EXPECT_GT(estimate.repairs, 0U);
    if (estimate.stripe_loss_probability > 0.0) {
        EXPECT_NEAR(estimate.nines, -std::log10(estimate.stripe_loss_probability), 1e-9);
    }
}

TEST(Durability, CompareSchemesKeepsTheOrderGiven) {
    const std::vector<vault::Scheme> schemes{vault::Scheme::replication(3),
                                             vault::Scheme{"8+4 erasure code", 8, 4}};
    const auto results =
        vault::compare_schemes(schemes, vault::DurabilityParams{0.02, 12.0}, 50'000, kSeed);
    ASSERT_EQ(results.size(), 2U);
    EXPECT_EQ(results[0].scheme, "3x replication");
    EXPECT_EQ(results[1].scheme, "8+4 erasure code");
}

}  // namespace
