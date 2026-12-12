#include <gtest/gtest.h>

#include <algorithm>
#include <random>
#include <vector>

#include "rte/binary_trie.hpp"
#include "rte/dir24_8.hpp"
#include "rte/generator.hpp"
#include "rte/poptrie.hpp"

namespace rte {
namespace {

Prefix pfx(const char* text) { return parse_prefix(text).value(); }

/// A nested random table: realistic lengths, many more-specifics, some /25+.
struct RandomTable {
    BinaryTrie trie;
    LinearTable oracle;
    std::vector<Prefix> prefixes;
};

RandomTable random_table(std::uint64_t seed, std::size_t count) {
    std::mt19937_64 rng(seed);
    RandomTable t;
    while (t.prefixes.size() < count) {
        int len = sample_prefix_length(rng);
        Addr addr = static_cast<Addr>(rng());
        if (!t.prefixes.empty() && rng() % 3 == 0) {
            const auto& parent = t.prefixes[rng() % t.prefixes.size()];
            if (parent.length < 32) {
                len = parent.length + 1 +
                      static_cast<int>(rng() % static_cast<std::uint64_t>(32 - parent.length));
                len = std::min(len, 32);
                addr = parent.network | (static_cast<Addr>(rng()) & ~mask_for(parent.length));
            }
        }
        const auto p = make_prefix(addr, len);
        const auto nh = static_cast<NextHopIndex>(1 + rng() % 200);
        if (t.trie.insert(p, nh)) {
            t.prefixes.push_back(p);
        }
        t.oracle.insert(p, nh);
    }
    return t;
}

/// Addresses at the edges of every prefix plus random ones.
std::vector<Addr> probes(const RandomTable& t, std::uint64_t seed) {
    std::mt19937_64 rng(seed);
    std::vector<Addr> out;
    for (const auto& p : t.prefixes) {
        out.push_back(p.first());
        out.push_back(p.last());
        out.push_back(p.first() - 1);
        out.push_back(p.last() + 1);
        out.push_back(p.network | (static_cast<Addr>(rng()) & ~mask_for(p.length)));
    }
    for (int i = 0; i < 2000; ++i) {
        out.push_back(static_cast<Addr>(rng()));
    }
    return out;
}

TEST(BinaryTrie, LongestMatchAndErase) {
    BinaryTrie trie;
    EXPECT_TRUE(trie.insert(pfx("81.0.0.0/8"), 1));
    EXPECT_TRUE(trie.insert(pfx("81.2.0.0/16"), 2));
    EXPECT_TRUE(trie.insert(pfx("81.2.64.0/20"), 3));
    EXPECT_FALSE(trie.insert(pfx("81.2.0.0/16"), 4));  // replace
    EXPECT_EQ(trie.size(), 3U);
    EXPECT_EQ(trie.lookup(make_addr(81, 2, 70, 1)), 3);
    EXPECT_EQ(trie.lookup(make_addr(81, 2, 1, 1)), 4);
    EXPECT_EQ(trie.lookup(make_addr(81, 9, 1, 1)), 1);
    EXPECT_EQ(trie.lookup(make_addr(82, 0, 0, 1)), kNoRoute);
    const auto m = trie.longest_match(make_addr(81, 2, 70, 1), 19);
    ASSERT_TRUE(m);
    EXPECT_EQ(m->length, 16);
    const auto nodes_before = trie.node_count();
    EXPECT_TRUE(trie.erase(pfx("81.2.64.0/20")));
    EXPECT_FALSE(trie.erase(pfx("81.2.64.0/20")));
    EXPECT_LT(trie.node_count(), nodes_before);  // the branch was pruned
    EXPECT_EQ(trie.lookup(make_addr(81, 2, 70, 1)), 4);
}

TEST(BinaryTrie, DefaultRouteAndHostRoutes) {
    BinaryTrie trie;
    (void)trie.insert(Prefix{0, 0}, 9);
    (void)trie.insert(pfx("203.0.113.7/32"), 5);
    EXPECT_EQ(trie.lookup(make_addr(1, 1, 1, 1)), 9);
    EXPECT_EQ(trie.lookup(make_addr(203, 0, 113, 7)), 5);
    EXPECT_EQ(trie.lookup(make_addr(203, 0, 113, 8)), 9);
}

class Differential : public ::testing::TestWithParam<std::uint64_t> {};

TEST_P(Differential, AllStructuresMatchTheOracle) {
    const auto table = random_table(GetParam(), 3000);
    const auto dir = Dir24_8::build(table.trie);
    const auto pop = Poptrie::build(table.trie);
    std::size_t checked = 0;
    for (const auto a : probes(table, GetParam() + 100)) {
        const auto expected = table.oracle.lookup(a);
        ASSERT_EQ(table.trie.lookup(a), expected) << format_addr(a);
        ASSERT_EQ(dir.lookup(a), expected) << format_addr(a);
        ASSERT_EQ(pop.lookup(a), expected) << format_addr(a);
        ++checked;
    }
    EXPECT_GT(checked, 15'000U);
}

INSTANTIATE_TEST_SUITE_P(Seeds, Differential, ::testing::Values(1, 2, 3));

TEST(Dir24_8, IncrementalUpdatesMatchAFullRebuild) {
    auto table = random_table(11, 2000);
    Dir24_8 dir = Dir24_8::build(table.trie);
    std::mt19937_64 rng(12);
    for (int step = 0; step < 600; ++step) {
        const auto& p = table.prefixes[rng() % table.prefixes.size()];
        if (rng() % 2 == 0) {
            if (table.trie.erase(p)) {
                table.oracle.erase(p);
                dir.erase(p, table.trie);
            }
        } else {
            const auto nh = static_cast<NextHopIndex>(1 + rng() % 200);
            (void)table.trie.insert(p, nh);
            table.oracle.insert(p, nh);
            ASSERT_TRUE(dir.insert(p, nh));
        }
    }
    EXPECT_TRUE(dir == Dir24_8::build(table.trie));
    for (const auto a : probes(table, 13)) {
        ASSERT_EQ(dir.lookup(a), table.oracle.lookup(a)) << format_addr(a);
    }
}

TEST(Dir24_8, DeleteHandsEntriesBackToTheCoveringRoute) {
    BinaryTrie trie;
    Dir24_8 dir;
    for (const auto& [text, nh] : std::vector<std::pair<const char*, NextHopIndex>>{
             {"81.0.0.0/8", 1}, {"81.2.0.0/16", 2}, {"81.2.3.0/24", 3}}) {
        (void)trie.insert(pfx(text), nh);
        ASSERT_TRUE(dir.insert(pfx(text), nh));
    }
    (void)trie.erase(pfx("81.2.0.0/16"));
    dir.erase(pfx("81.2.0.0/16"), trie);
    EXPECT_EQ(dir.lookup(make_addr(81, 2, 9, 9)), 1);  // back to the /8
    EXPECT_EQ(dir.lookup(make_addr(81, 2, 3, 9)), 3);  // the /24 is untouched
    EXPECT_EQ(dir.last_write_count(), 255U);           // 256 /24 slots minus the /24's own
}

TEST(Dir24_8, SecondLevelGroupsAreAllocatedAndCollapsed) {
    BinaryTrie trie;
    Dir24_8 dir;
    (void)trie.insert(pfx("91.210.3.0/24"), 1);
    ASSERT_TRUE(dir.insert(pfx("91.210.3.0/24"), 1));
    (void)trie.insert(pfx("91.210.3.64/27"), 2);
    ASSERT_TRUE(dir.insert(pfx("91.210.3.64/27"), 2));
    (void)trie.insert(pfx("91.210.3.70/32"), 3);
    ASSERT_TRUE(dir.insert(pfx("91.210.3.70/32"), 3));
    EXPECT_EQ(dir.groups_in_use(), 1U);
    EXPECT_EQ(dir.lookup(make_addr(91, 210, 3, 70)), 3);
    EXPECT_EQ(dir.lookup(make_addr(91, 210, 3, 71)), 2);
    EXPECT_EQ(dir.lookup(make_addr(91, 210, 3, 200)), 1);
    // Replacing the covering /24 must not overwrite the more-specifics.
    (void)trie.insert(pfx("91.210.3.0/24"), 4);
    ASSERT_TRUE(dir.insert(pfx("91.210.3.0/24"), 4));
    EXPECT_EQ(dir.lookup(make_addr(91, 210, 3, 71)), 2);
    EXPECT_EQ(dir.lookup(make_addr(91, 210, 3, 200)), 4);
    for (const char* text : {"91.210.3.64/27", "91.210.3.70/32"}) {
        (void)trie.erase(pfx(text));
        dir.erase(pfx(text), trie);
    }
    EXPECT_EQ(dir.groups_in_use(), 0U);  // collapsed back into the first level
    EXPECT_EQ(dir.lookup(make_addr(91, 210, 3, 70)), 4);
}

TEST(Poptrie, EmptyDefaultOnlyAndDeepRoutes) {
    BinaryTrie trie;
    EXPECT_EQ(Poptrie::build(trie).lookup(make_addr(8, 8, 8, 8)), kNoRoute);
    (void)trie.insert(Prefix{0, 0}, 7);
    EXPECT_EQ(Poptrie::build(trie).lookup(make_addr(8, 8, 8, 8)), 7);
    (void)trie.insert(pfx("8.8.8.8/32"), 3);
    (void)trie.insert(pfx("8.8.8.0/28"), 2);
    const auto pop = Poptrie::build(trie);
    EXPECT_EQ(pop.lookup(make_addr(8, 8, 8, 8)), 3);
    EXPECT_EQ(pop.lookup(make_addr(8, 8, 8, 9)), 2);
    EXPECT_EQ(pop.lookup(make_addr(8, 8, 8, 16)), 7);  // just outside the /28
    EXPECT_LT(pop.memory_bytes(), 512U * 1024U);
}

TEST(Poptrie, LeafRunsAreCompressed) {
    // 1,024 adjacent /26s with the same next hop compress to very few leaves.
    BinaryTrie trie;
    for (Addr i = 0; i < 1024; ++i) {
        (void)trie.insert(make_prefix(make_addr(81, 0, 0, 0) + (i << 6), 26), 5);
    }
    (void)trie.insert(pfx("81.0.0.0/8"), 1);
    const auto pop = Poptrie::build(trie);
    EXPECT_LE(pop.leaf_count(), 64U);  // 4,096 without run compression
    EXPECT_EQ(pop.lookup(make_addr(81, 0, 1, 1)), 5);
    EXPECT_EQ(pop.lookup(make_addr(81, 9, 1, 1)), 1);
}

}  // namespace
}  // namespace rte
