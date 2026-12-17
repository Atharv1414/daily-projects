#include "cat/thread_pool.hpp"

#include <gtest/gtest.h>

#include <atomic>
#include <numeric>
#include <stdexcept>
#include <vector>

TEST(ThreadPool, ParallelForVisitsEveryIndexExactlyOnce) {
    cat::ThreadPool pool(4);
    std::vector<std::atomic<int>> hits(10'007);
    cat::parallel_for(pool, hits.size(), 64, [&](std::size_t b, std::size_t e) {
        for (std::size_t i = b; i < e; ++i) hits[i].fetch_add(1);
    });
    for (const auto& h : hits) ASSERT_EQ(h.load(), 1);
}

TEST(ThreadPool, EmptyRangeAndZeroGrainAreFine) {
    cat::ThreadPool pool(2);
    int calls = 0;
    cat::parallel_for(pool, 0, 10, [&](std::size_t, std::size_t) { ++calls; });
    EXPECT_EQ(calls, 0);
    std::atomic<int> sum{0};
    cat::parallel_for(pool, 5, 0,
                      [&](std::size_t b, std::size_t e) { sum += static_cast<int>(e - b); });
    EXPECT_EQ(sum.load(), 5);
}

TEST(ThreadPool, FirstExceptionIsRethrownAfterAllChunksFinish) {
    cat::ThreadPool pool(3);
    std::atomic<int> finished{0};
    EXPECT_THROW(cat::parallel_for(pool, 100, 1,
                                   [&](std::size_t b, std::size_t) {
                                       finished.fetch_add(1);
                                       if (b == 42) throw std::runtime_error("bad year");
                                   }),
                 std::runtime_error);
    EXPECT_EQ(finished.load(), 100);
}

TEST(ThreadPool, TasksSubmittedFromWorkersAreStolenByIdleOnes) {
    cat::ThreadPool pool(4);
    std::atomic<int> done{0};
    std::latch all(200);
    // One task fans out 199 more onto its own worker's deque; the others must steal them.
    pool.submit([&] {
        for (int i = 0; i < 199; ++i) {
            pool.submit([&] {
                volatile double x = 0;
                for (int k = 0; k < 20'000; ++k) x = x + k;
                done.fetch_add(1);
                all.count_down();
            });
        }
        done.fetch_add(1);
        all.count_down();
    });
    all.wait();
    EXPECT_EQ(done.load(), 200);
    EXPECT_GT(pool.steals(), 0U);
}

TEST(ThreadPool, ManyShortRoundsDoNotDeadlock) {
    cat::ThreadPool pool(4);
    long total = 0;
    for (int round = 0; round < 300; ++round) {
        std::vector<long> part(8, 0);
        cat::parallel_for(pool, 8, 1,
                          [&](std::size_t b, std::size_t) { part[b] = static_cast<long>(b); });
        total += std::accumulate(part.begin(), part.end(), 0L);
    }
    EXPECT_EQ(total, 300L * 28L);
}
