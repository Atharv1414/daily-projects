#include <gtest/gtest.h>

#include <algorithm>
#include <atomic>
#include <optional>
#include <random>
#include <thread>
#include <vector>

#include "rte/fib.hpp"
#include "rte/generator.hpp"
#include "rte/router.hpp"

namespace rte {
namespace {

TEST(Fib, BothCopiesConvergeToAFullRebuild) {
    Fib fib;
    std::mt19937_64 rng(5);
    BinaryTrie expected;
    std::vector<Prefix> known;
    for (int batch = 0; batch < 40; ++batch) {
        std::vector<FibChange> changes;
        std::vector<Prefix> in_batch;
        for (int i = 0; i < 25; ++i) {
            Prefix p;
            if (!known.empty() && rng() % 3 == 0) {
                p = known[rng() % known.size()];
            } else {
                p = make_prefix(static_cast<Addr>(rng()), 8 + static_cast<int>(rng() % 25));
            }
            if (std::find(in_batch.begin(), in_batch.end(), p) != in_batch.end()) {
                continue;  // the RIB coalesces: one change per prefix per batch
            }
            in_batch.push_back(p);
            const auto old_nh = expected.find(p).value_or(kNoRoute);
            const auto new_nh = (rng() % 4 == 0 && old_nh != kNoRoute)
                                    ? kNoRoute
                                    : static_cast<NextHopIndex>(1 + rng() % 50);
            changes.push_back({p, old_nh, new_nh});
            if (new_nh == kNoRoute) {
                (void)expected.erase(p);
            } else {
                (void)expected.insert(p, new_nh);
                known.push_back(p);
            }
        }
        const auto stats = fib.apply(changes);
        EXPECT_EQ(stats.changes, changes.size());
    }
    EXPECT_TRUE(fib.copies_identical());
    const auto rebuilt = Dir24_8::build(expected);
    const auto view = fib.acquire();
    for (int i = 0; i < 200'000; ++i) {
        const auto a = static_cast<Addr>(rng());
        ASSERT_EQ(view.lookup(a), rebuilt.lookup(a));
    }
    EXPECT_EQ(fib.version(), 40U);
}

TEST(Fib, ReadersNeverSeeAHalfAppliedBatch) {
    // Each batch moves 64 /24s together from next hop k to k+1. A reader that
    // looks all 64 up through one view must see a single next hop.
    Fib fib;
    std::vector<Prefix> group;
    for (Addr i = 0; i < 64; ++i) {
        group.push_back(make_prefix(make_addr(81, 2, 0, 0) + (i << 8), 24));
    }
    std::atomic<bool> stop{false};
    std::atomic<int> torn{0};
    std::atomic<int> views{0};
    std::vector<std::jthread> readers;
    for (int r = 0; r < 3; ++r) {
        readers.emplace_back([&] {
            while (!stop.load()) {
                const auto view = fib.acquire();
                const auto first = view.lookup(group.front().network + 7);
                for (const auto& p : group) {
                    if (view.lookup(p.network + 7) != first) {
                        torn.fetch_add(1);
                    }
                }
                views.fetch_add(1);
            }
        });
    }
    while (views.load() < 3) {  // make sure the readers are running first
        std::this_thread::yield();
    }
    NextHopIndex current = kNoRoute;
    for (NextHopIndex next = 1; next <= 60; ++next) {
        std::vector<FibChange> changes;
        for (const auto& p : group) {
            changes.push_back({p, current, next});
        }
        (void)fib.apply(changes);
        current = next;
    }
    stop = true;
    readers.clear();
    EXPECT_EQ(torn.load(), 0);
    EXPECT_GT(views.load(), 0);
    EXPECT_EQ(fib.acquire().lookup(make_addr(81, 2, 5, 1)), 60);
}

TEST(Fib, AHeldViewKeepsItsVersion) {
    Fib fib;
    const auto p = make_prefix(make_addr(81, 2, 0, 0), 16);
    (void)fib.apply(std::vector<FibChange>{{p, kNoRoute, 1}});
    std::optional<Fib::View> old_view = fib.acquire();
    std::atomic<bool> done{false};
    std::jthread writer([&] {
        (void)fib.apply(std::vector<FibChange>{{p, 1, 2}});
        done = true;
    });
    // The writer publishes, then waits for this view before its second pass.
    while (fib.version() < 2) {
        std::this_thread::yield();
    }
    EXPECT_EQ(old_view->lookup(make_addr(81, 2, 1, 1)), 1);
    EXPECT_EQ(fib.acquire().lookup(make_addr(81, 2, 1, 1)), 2);
    EXPECT_FALSE(done.load()) << "the writer must wait for the old view";
    old_view.reset();  // releasing it lets the writer finish
    writer.join();
    EXPECT_TRUE(done.load());
    EXPECT_TRUE(fib.copies_identical());
}

class Scenarios : public ::testing::Test {
  protected:
    static ScenarioConfig small() {
        ScenarioConfig c;
        c.prefixes = 4000;
        c.updates = 6000;
        c.seed = 21;
        c.flapping_prefixes = 20;
        return c;
    }
};

TEST_F(Scenarios, GeneratorIsDeterministic) {
    const auto a = generate_scenario(small());
    const auto b = generate_scenario(small());
    ASSERT_EQ(a.initial.size(), b.initial.size());
    ASSERT_EQ(a.updates.size(), b.updates.size());
    for (std::size_t i = 0; i < a.updates.size(); i += 97) {
        EXPECT_EQ(format_event(a.updates[i]), format_event(b.updates[i]));
    }
    // Time ordered.
    for (std::size_t i = 1; i < a.updates.size(); ++i) {
        ASSERT_LE(a.updates[i - 1].time, a.updates[i].time);
    }
}

TEST_F(Scenarios, ReplayKeepsTheFibInStepWithTheRib) {
    const auto s = generate_scenario(small());
    Router router(s.peers);
    router.load(s.initial);
    EXPECT_GT(router.rib().prefix_count(), 4000U);
    EXPECT_EQ(router.fib().route_count(), router.rib().prefix_count());
    const auto stats = router.replay(s.updates);
    EXPECT_EQ(stats.events, s.updates.size());
    EXPECT_LE(stats.fib_changes, stats.rib_changes);
    EXPECT_EQ(stats.peer_resets, 1U);
    EXPECT_TRUE(router.fib().copies_identical());

    // The FIB holds exactly the RIB's best paths, and the fast table agrees
    // with a from-scratch build of them.
    std::size_t bests = 0;
    BinaryTrie expected;
    router.rib().for_each_best([&](const Prefix& p, NextHopIndex nh) {
        EXPECT_EQ(router.fib().reference().find(p), nh) << format_prefix(p);
        (void)expected.insert(p, nh);
        ++bests;
    });
    EXPECT_EQ(router.fib().route_count(), bests);
    const auto rebuilt = Dir24_8::build(expected);
    const auto view = router.fib().acquire();
    std::mt19937_64 rng(3);
    for (int i = 0; i < 100'000; ++i) {
        const auto a = static_cast<Addr>(rng());
        ASSERT_EQ(view.lookup(a), rebuilt.lookup(a)) << format_addr(a);
    }
    // Policy filters saw the injected noise.
    const auto& rejects = router.rib().stats().rejects;
    EXPECT_GT(rejects[static_cast<std::size_t>(RejectReason::Martian)], 0U);
    EXPECT_GT(rejects[static_cast<std::size_t>(RejectReason::TooSpecific)], 0U);
}

TEST_F(Scenarios, LongerBatchesCoalesceMore) {
    const auto s = generate_scenario(small());
    RouterConfig fast;
    fast.batch_interval_seconds = 0.01;
    RouterConfig slow;
    slow.batch_interval_seconds = 5.0;
    Router a(s.peers, fast);
    Router b(s.peers, slow);
    a.load(s.initial);
    b.load(s.initial);
    const auto sa = a.replay(s.updates);
    const auto sb = b.replay(s.updates);
    EXPECT_EQ(sa.rib_changes, sb.rib_changes);
    EXPECT_LT(sb.fib_changes, sa.fib_changes);
    EXPECT_LT(sb.batches, sa.batches);
    EXPECT_GT(percentile(sb.batch_apply_us, 100), 0.0);
}

TEST(Percentile, NearestRank) {
    EXPECT_EQ(percentile({}, 50), 0.0);
    EXPECT_EQ(percentile({5.0}, 99), 5.0);
    EXPECT_EQ(percentile({1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, 50), 5.0);
    EXPECT_EQ(percentile({1, 2, 3, 4, 5, 6, 7, 8, 9, 10}, 100), 10.0);
}

}  // namespace
}  // namespace rte
