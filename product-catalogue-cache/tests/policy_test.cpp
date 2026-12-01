#include "pcc/policy.hpp"

#include <gtest/gtest.h>

#include <unordered_set>

#include "pcc/random.hpp"
#include "pcc/simulator.hpp"

namespace {

using pcc::Key;

/// Drives a policy like a cache would and returns whether the access hit.
bool access(pcc::EvictionPolicy& policy, Key key) {
    if (policy.contains(key)) {
        policy.on_hit(key);
        return true;
    }
    policy.on_miss(key);
    (void)policy.on_insert(key);
    return false;
}

TEST(Lru, EvictsLeastRecentlyUsed) {
    pcc::LruPolicy lru(3);
    access(lru, 1);
    access(lru, 2);
    access(lru, 3);
    access(lru, 1);  // 2 is now least recent
    const auto outcome = lru.on_insert(4);
    ASSERT_TRUE(outcome.evicted);
    EXPECT_EQ(*outcome.evicted, 2U);
    EXPECT_TRUE(lru.contains(1));
    EXPECT_FALSE(lru.contains(2));
}

TEST(Slru, SecondHitPromotesToProtected) {
    pcc::SlruPolicy slru(10);
    access(slru, 1);
    EXPECT_FALSE(slru.in_protected(1));
    access(slru, 1);
    EXPECT_TRUE(slru.in_protected(1));
}

TEST(Slru, ScanCannotEvictProtectedKeys) {
    pcc::SlruPolicy slru(10);
    for (Key k = 1; k <= 5; ++k) {
        access(slru, k);
        access(slru, k);  // protected
    }
    for (Key k = 100; k < 1000; ++k) {
        access(slru, k);  // one-off scan
    }
    for (Key k = 1; k <= 5; ++k) {
        EXPECT_TRUE(slru.contains(k)) << k;
    }
}

TEST(Arc, AdaptsTowardsRecencyOnGhostHits) {
    pcc::ArcPolicy arc(4);
    access(arc, 1);
    access(arc, 2);
    access(arc, 1);  // 1 and 2 move to the frequency list T2
    access(arc, 2);
    access(arc, 3);
    access(arc, 4);  // full: T1 = {4, 3}, T2 = {2, 1}
    access(arc, 5);  // evicts 3 into ghost list B1
    EXPECT_FALSE(arc.contains(3));
    EXPECT_EQ(arc.ghost_size(), 1U);
    EXPECT_EQ(arc.target_recency(), 0U);
    access(arc, 3);  // ghost hit: recency list deserved more room
    EXPECT_EQ(arc.target_recency(), 1U);
    EXPECT_TRUE(arc.contains(3));
    EXPECT_EQ(arc.size(), 4U);
}

TEST(Arc, PureScanLeavesNoGhosts) {
    pcc::ArcPolicy arc(4);
    for (Key k = 1; k <= 20; ++k) {
        access(arc, k);
    }
    EXPECT_EQ(arc.size(), 4U);
    EXPECT_EQ(arc.ghost_size(), 0U);  // T1 full of one-timers: dropped without ghosts
}

TEST(Arc, KeepsFrequentKeysThroughScan) {
    pcc::ArcPolicy arc(20);
    for (int round = 0; round < 3; ++round) {
        for (Key k = 1; k <= 10; ++k) {
            access(arc, k);
        }
    }
    for (Key k = 1000; k < 1100; ++k) {
        access(arc, k);
    }
    int kept = 0;
    for (Key k = 1; k <= 10; ++k) {
        kept += arc.contains(k) ? 1 : 0;
    }
    EXPECT_GE(kept, 8);
}

TEST(WTinyLfu, RejectsOneHitWondersInFavourOfPopularKeys) {
    pcc::WTinyLfuPolicy tiny(100);
    for (int round = 0; round < 5; ++round) {
        for (Key k = 1; k <= 90; ++k) {
            access(tiny, k);
        }
    }
    for (Key k = 10'000; k < 20'000; ++k) {
        access(tiny, k);             // crawler scan of cold products...
        access(tiny, 1 + (k % 90));  // ...while shoppers keep buying best-sellers
    }
    int kept = 0;
    for (Key k = 1; k <= 90; ++k) {
        kept += tiny.contains(k) ? 1 : 0;
    }
    EXPECT_GE(kept, 85);
    EXPECT_GT(tiny.rejections(), 9'000U);
}

TEST(WTinyLfu, WindowIsOnePercentButAtLeastOne) {
    EXPECT_EQ(pcc::WTinyLfuPolicy(1000).window_capacity(), 10U);
    EXPECT_EQ(pcc::WTinyLfuPolicy(10).window_capacity(), 1U);
    EXPECT_EQ(pcc::WTinyLfuPolicy(1).window_capacity(), 1U);
}

TEST(WTinyLfu, NewKeyEntersTheWindow) {
    pcc::WTinyLfuPolicy tiny(100);
    access(tiny, 7);
    EXPECT_TRUE(tiny.in_window(7));
}

TEST(Policies, ZeroCapacityIsRejected) {
    for (const auto kind : pcc::all_policy_kinds()) {
        EXPECT_THROW((void)pcc::make_policy(kind, 0), std::invalid_argument);
    }
}

TEST(Policies, ParseRoundTrips) {
    for (const auto kind : pcc::all_policy_kinds()) {
        EXPECT_EQ(pcc::parse_policy_kind(pcc::to_string(kind)), kind);
    }
    EXPECT_FALSE(pcc::parse_policy_kind("fifo"));
}

/// Property test over random operation sequences for every policy: the resident set never
/// exceeds capacity, `contains` agrees with a model rebuilt from outcomes, and evicted keys are
/// always ones that were resident.
class PolicyInvariants : public ::testing::TestWithParam<std::tuple<pcc::PolicyKind, std::size_t>> {
};

TEST_P(PolicyInvariants, ResidentSetStaysConsistent) {
    const auto [kind, capacity] = GetParam();
    auto policy = pcc::make_policy(kind, capacity);
    std::unordered_set<Key> model;
    pcc::Rng rng(capacity * 31 + static_cast<std::size_t>(kind));
    for (int op = 0; op < 20'000; ++op) {
        const Key key = rng.below(capacity * 4);
        if (rng.below(10) == 0) {
            policy->on_remove(key);
            model.erase(key);
        } else if (policy->contains(key)) {
            ASSERT_TRUE(model.contains(key));
            policy->on_hit(key);
        } else {
            ASSERT_FALSE(model.contains(key));
            policy->on_miss(key);
            const auto outcome = policy->on_insert(key);
            model.insert(key);
            if (outcome.evicted) {
                ASSERT_TRUE(model.contains(*outcome.evicted));
                model.erase(*outcome.evicted);
            }
        }
        ASSERT_LE(policy->size(), capacity);
        ASSERT_EQ(policy->size(), model.size());
    }
}

INSTANTIATE_TEST_SUITE_P(AllPolicies, PolicyInvariants,
                         ::testing::Combine(::testing::ValuesIn(pcc::all_policy_kinds()),
                                            ::testing::Values(std::size_t{1}, std::size_t{2},
                                                              std::size_t{7}, std::size_t{64})),
                         [](const auto& param_info) {
                             return std::string(pcc::to_string(std::get<0>(param_info.param))) +
                                    "_cap" + std::to_string(std::get<1>(param_info.param));
                         });

}  // namespace
