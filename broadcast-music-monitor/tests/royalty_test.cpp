#include "bmm/royalty.hpp"

#include <gtest/gtest.h>

#include <numeric>

#include "bmm/rng.hpp"

namespace bmm {
namespace {

std::int64_t total(const std::vector<Payment>& payments) {
    return std::accumulate(payments.begin(), payments.end(), std::int64_t{0},
                           [](std::int64_t sum, const Payment& p) { return sum + p.pence; });
}

TEST(Royalty, SplitsByTimeOnAir) {
    const std::vector<Usage> usage = {{1, 1, 100}, {2, 3, 300}};
    const auto paid = share_fee(10000, usage);
    ASSERT_EQ(paid.size(), 2U);
    EXPECT_EQ(paid[0].usage.track, 2U);
    EXPECT_EQ(paid[0].pence, 7500);
    EXPECT_EQ(paid[1].pence, 2500);
}

TEST(Royalty, AddsUpToThePennyForAnySplit) {
    Rng rng(8);
    for (int round = 0; round < 300; ++round) {
        std::vector<Usage> usage;
        const std::size_t n = 1 + rng.index(60);
        for (std::uint32_t t = 0; t < n; ++t) usage.push_back({t, 1, rng.uniform(0.1, 400)});
        const auto fee = static_cast<std::int64_t>(1 + rng.index(5'000'000));
        EXPECT_EQ(total(share_fee(fee, usage)), fee);
    }
}

TEST(Royalty, OddPenniesGoToTheLargestRemainders) {
    const std::vector<Usage> usage = {{1, 1, 10}, {2, 1, 10}, {3, 1, 10}};
    const auto paid = share_fee(100, usage);
    EXPECT_EQ(paid[0].pence, 34);
    EXPECT_EQ(paid[0].usage.track, 1U);  // ties broken by track, so a rerun pays the same
    EXPECT_EQ(paid[2].pence, 33);
}

TEST(Royalty, NothingPlayedOrNothingToPay) {
    EXPECT_TRUE(share_fee(1000, {}).empty());
    const std::vector<Usage> silent = {{1, 1, 0}};
    EXPECT_TRUE(share_fee(1000, silent).empty());
    const std::vector<Usage> some = {{1, 1, 5}};
    EXPECT_TRUE(share_fee(0, some).empty());
}

TEST(Royalty, UsageMergesPlaysAndIgnoresUnknownMusic) {
    const std::vector<Play> log = {{4, 0, 60, 0, 1, 0, 0}, {4, 100, 130, 0, 1, 0, 0}};
    const auto usage = usage_from_log(log);
    ASSERT_EQ(usage.size(), 1U);
    EXPECT_EQ(usage[0].plays, 2U);
    EXPECT_DOUBLE_EQ(usage[0].seconds, 90);
    const std::vector<TruePlay> truth = {{std::nullopt, 0, 50, 0}, {4, 50, 60, 0}};
    EXPECT_DOUBLE_EQ(usage_from_truth(truth).at(0).seconds, 10);
}

TEST(Royalty, MisallocationCountsEachWrongPoundOnce) {
    const std::vector<Payment> correct = {{{1, 1, 1}, 600}, {{2, 1, 1}, 400}};
    const std::vector<Payment> paid = {{{1, 1, 1}, 500}, {{2, 1, 1}, 400}, {{3, 1, 1}, 100}};
    EXPECT_EQ(misallocated(paid, correct), 100);
    EXPECT_EQ(misallocated(correct, correct), 0);
}

}  // namespace
}  // namespace bmm
