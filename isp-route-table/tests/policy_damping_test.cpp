#include <gtest/gtest.h>

#include "rte/damping.hpp"
#include "rte/policy.hpp"

namespace rte {
namespace {

Peer transit() {
    return Peer{1, "transit", 64497, PeerType::Ebgp, Relationship::Transit, 1, 0, 10};
}

PathAttributes path(std::vector<Asn> as_path) {
    PathAttributes a;
    a.as_path = std::move(as_path);
    a.next_hop = make_addr(192, 0, 2, 2);
    return a;
}

class Martians : public ::testing::TestWithParam<const char*> {};

TEST_P(Martians, AreRejected) {
    const auto p = parse_prefix(GetParam());
    ASSERT_TRUE(p.ok());
    EXPECT_TRUE(is_martian(*p)) << GetParam();
    EXPECT_EQ(check_import(*p, path({64497, 9}), transit(), {}), RejectReason::Martian);
}

INSTANTIATE_TEST_SUITE_P(Reserved, Martians,
                         ::testing::Values("10.1.0.0/16", "192.168.4.0/24", "172.20.0.0/14",
                                           "100.64.0.0/10", "127.0.0.0/8", "169.254.1.0/24",
                                           "224.0.0.0/4", "198.51.100.0/24",
                                           "8.0.0.0/5" /* covers 10/8 */));

TEST(Policy, AcceptsANormalRoute) {
    const auto p = make_prefix(make_addr(81, 2, 64, 0), 20);
    EXPECT_FALSE(is_martian(p));
    EXPECT_EQ(check_import(p, path({64497, 65540, 9}), transit(), {}), RejectReason::None);
}

TEST(Policy, RejectsLeaksAndLoops) {
    const auto p = make_prefix(make_addr(81, 2, 64, 0), 20);
    const ImportPolicy policy;
    EXPECT_EQ(
        check_import(make_prefix(make_addr(81, 2, 64, 128), 25), path({64497}), transit(), policy),
        RejectReason::TooSpecific);
    EXPECT_EQ(check_import(p, path({64497, 64500, 9}), transit(), policy), RejectReason::AsLoop);
    EXPECT_EQ(check_import(p, path({}), transit(), policy), RejectReason::EmptyAsPath);
    EXPECT_EQ(check_import(p, path({65545, 9}), transit(), policy), RejectReason::FirstAsMismatch);
    EXPECT_EQ(check_import(p, path(std::vector<Asn>(60, 64497)), transit(), policy),
              RejectReason::PathTooLong);
}

TEST(Policy, DefaultRouteOnlyFromTransitAndIbgpMayBeLong) {
    auto customer = transit();
    customer.relationship = Relationship::Customer;
    const Prefix def{0, 0};
    EXPECT_EQ(check_import(def, path({64497}), transit(), {}), RejectReason::None);
    EXPECT_EQ(check_import(def, path({64497}), customer, {}), RejectReason::DefaultRoute);
    Peer rr{7, "rr", 64500, PeerType::Ibgp, Relationship::Internal, 2, 0, 3};
    EXPECT_EQ(check_import(make_prefix(make_addr(91, 210, 3, 64), 27), path({}), rr, {}),
              RejectReason::None);
}

TEST(Policy, LocalPrefFollowsTheMoney) {
    EXPECT_GT(default_local_pref(Relationship::Customer),
              default_local_pref(Relationship::Peering));
    EXPECT_GT(default_local_pref(Relationship::Peering), default_local_pref(Relationship::Transit));
}

TEST(Damping, SuppressesAfterRepeatedFlapsAndReusesAfterDecay) {
    FlapDamper damper;
    const FlapDamper::Key key{2, make_prefix(make_addr(81, 2, 0, 0), 16)};
    EXPECT_FALSE(damper.record_withdraw(key, 0.0));   // 1000
    EXPECT_FALSE(damper.record_withdraw(key, 60.0));  // ~1955
    EXPECT_TRUE(damper.record_withdraw(key, 120.0));  // ~2870, over 2000
    EXPECT_TRUE(damper.is_suppressed(key, 600.0));
    EXPECT_TRUE(damper.collect_reusable(600.0).empty());
    // 2870 * 2^(-t/900) < 750 after about 29 minutes.
    const auto reusable = damper.collect_reusable(120.0 + 1800.0);
    ASSERT_EQ(reusable.size(), 1U);
    EXPECT_EQ(reusable.front(), key);
    EXPECT_FALSE(damper.is_suppressed(key, 1920.0));
}

TEST(Damping, PenaltyHalvesEveryHalfLife) {
    FlapDamper damper;
    const FlapDamper::Key key{1, make_prefix(make_addr(81, 2, 0, 0), 16)};
    (void)damper.record_withdraw(key, 0.0);
    EXPECT_NEAR(damper.penalty(key, 900.0), 500.0, 1e-6);
    EXPECT_NEAR(damper.penalty(key, 1800.0), 250.0, 1e-6);
}

TEST(Damping, PenaltyIsCappedSoSuppressionEnds) {
    DampingConfig config;
    FlapDamper damper(config);
    const FlapDamper::Key key{1, make_prefix(make_addr(81, 2, 0, 0), 16)};
    for (int i = 0; i < 200; ++i) {
        (void)damper.record_withdraw(key, static_cast<double>(i));
    }
    EXPECT_LE(damper.penalty(key, 200.0), config.max_penalty() + 1e-6);
    EXPECT_FALSE(damper.collect_reusable(200.0 + config.max_suppress_seconds + 1.0).empty());
}

TEST(Damping, DisabledNeverSuppresses) {
    DampingConfig config;
    config.enabled = false;
    FlapDamper damper(config);
    const FlapDamper::Key key{1, make_prefix(make_addr(81, 2, 0, 0), 16)};
    for (int i = 0; i < 10; ++i) {
        EXPECT_FALSE(damper.record_withdraw(key, static_cast<double>(i)));
    }
}

}  // namespace
}  // namespace rte
