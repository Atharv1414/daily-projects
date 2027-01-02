#include "disclosure/cluster.hpp"

#include <gtest/gtest.h>

#include <atomic>
#include <random>
#include <set>
#include <stdexcept>

#include "disclosure/parallel.hpp"

namespace disclosure {
namespace {

TEST(GroupTest, AChainIsNotOneGroup) {
    // 0-1-2-3: neighbours are alike, the two ends are not.
    const std::vector<Link> chain{{0, 1, 0.8}, {1, 2, 0.8}, {2, 3, 0.8}};
    const auto groups = group_around_leads(4, chain);
    ASSERT_EQ(groups.size(), 1U);
    EXPECT_EQ(groups[0].lead, 1U);
    EXPECT_EQ(groups[0].members.size(), 2U);  // 3 is left to be read by itself
    EXPECT_EQ(group_by_chains(4, chain), (std::vector<std::uint32_t>{0, 0, 0, 0}));
}

TEST(GroupTest, RandomLinksGiveDisjointGroupsOfDirectNeighbours) {
    std::mt19937 random{5};
    for (int round = 0; round < 50; ++round) {
        std::set<std::pair<std::uint32_t, std::uint32_t>> pairs;
        for (int i = 0; i < 60; ++i) {
            const auto a = static_cast<std::uint32_t>(random() % 40);
            const auto b = static_cast<std::uint32_t>(random() % 40);
            if (a < b) pairs.emplace(a, b);
        }
        std::vector<Link> links;
        for (const auto& [a, b] : pairs) links.push_back({a, b, 0.9});
        std::set<std::uint32_t> placed;
        for (const auto& group : group_around_leads(40, links)) {
            EXPECT_TRUE(placed.insert(group.lead).second);
            EXPECT_FALSE(group.members.empty());
            for (const auto& member : group.members) {
                EXPECT_TRUE(placed.insert(member.item).second);
                EXPECT_TRUE(pairs.contains(std::minmax(group.lead, member.item)));
            }
        }
        for (const auto& [a, b] : pairs) EXPECT_TRUE(placed.contains(a) || placed.contains(b));
    }
}

TEST(ParallelTest, VisitsEveryIndexOnce) {
    for (const unsigned threads : {1U, 3U, 16U}) {
        std::vector<std::atomic<int>> visits(1000);
        parallel_for(visits.size(), threads, [&](std::size_t i) { ++visits[i]; }, 7);
        for (const auto& v : visits) EXPECT_EQ(v.load(), 1);
    }
}

TEST(ParallelTest, AnExceptionReachesTheCaller) {
    const auto work = [](std::size_t i) {
        if (i == 500) throw std::runtime_error("item 500");
    };
    EXPECT_THROW(parallel_for(1000, 4, work), std::runtime_error);
}

}  // namespace
}  // namespace disclosure
