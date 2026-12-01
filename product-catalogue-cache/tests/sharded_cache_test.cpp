#include "pcc/sharded_cache.hpp"

#include <gtest/gtest.h>

#include <atomic>
#include <chrono>
#include <latch>
#include <stdexcept>
#include <thread>
#include <vector>

namespace {

using pcc::CacheConfig;
using pcc::ManualClock;
using pcc::PutStatus;
using pcc::ShardedCache;

struct Fixture : ::testing::Test {
    std::shared_ptr<ManualClock> clock = std::make_shared<ManualClock>(1'000);
    ShardedCache make(std::size_t capacity = 100, std::size_t shards = 4) {
        CacheConfig config;
        config.capacity = capacity;
        config.shards = shards;
        config.timer_tick_ms = 1;
        return ShardedCache(config, clock);
    }
};

TEST_F(Fixture, PutThenGetRoundTrips) {
    auto cache = make();
    EXPECT_EQ(cache.put("sku-1", R"({"price":9.99})"), PutStatus::Stored);
    EXPECT_EQ(cache.get("sku-1"), R"({"price":9.99})");
    EXPECT_FALSE(cache.get("sku-2"));
    const auto stats = cache.stats();
    EXPECT_EQ(stats.hits, 1U);
    EXPECT_EQ(stats.misses, 1U);
    EXPECT_EQ(stats.entries, 1U);
}

TEST_F(Fixture, OverwriteReplacesValueAndTtl) {
    auto cache = make();
    cache.put("sku-1", "old", 100);
    cache.put("sku-1", "new", 0);
    clock->advance(500);
    EXPECT_EQ(cache.get("sku-1"), "new");
    EXPECT_EQ(cache.ttl_remaining("sku-1"), 0U);
    EXPECT_EQ(cache.size(), 1U);
}

TEST_F(Fixture, EntriesExpireLazilyAndThroughTheWheel) {
    auto cache = make();
    cache.put("a", "1", 100);
    cache.put("b", "2", 300);
    EXPECT_EQ(cache.ttl_remaining("a"), 100U);
    clock->advance(150);
    EXPECT_FALSE(cache.get("a"));
    EXPECT_EQ(cache.get("b"), "2");
    clock->advance(200);
    EXPECT_EQ(cache.expire_now(), 1U);
    EXPECT_EQ(cache.size(), 0U);
    EXPECT_EQ(cache.stats().expirations, 2U);
}

TEST_F(Fixture, DefaultTtlApplies) {
    CacheConfig config;
    config.capacity = 10;
    config.shards = 1;
    config.default_ttl_ms = 50;
    ShardedCache cache(config, clock);
    cache.put("a", "1");
    clock->advance(51);
    EXPECT_FALSE(cache.get("a"));
}

TEST_F(Fixture, CapacityIsEnforcedWithEvictions) {
    auto cache = make(40, 4);
    for (int i = 0; i < 1'000; ++i) {
        cache.put("sku-" + std::to_string(i), "v");
    }
    EXPECT_LE(cache.size(), 40U);
    EXPECT_GE(cache.stats().evictions, 960U);
}

TEST_F(Fixture, OversizeValuesAreRejected) {
    CacheConfig config;
    config.max_value_bytes = 8;
    ShardedCache cache(config, clock);
    EXPECT_EQ(cache.put("a", "123456789"), PutStatus::TooLarge);
    EXPECT_FALSE(cache.get("a"));
    EXPECT_EQ(cache.stats().oversize_rejections, 1U);
}

TEST_F(Fixture, InvalidKeysThrow) {
    auto cache = make();
    EXPECT_THROW(cache.put("", "v"), pcc::CacheError);
    EXPECT_THROW(cache.put("has space", "v"), pcc::CacheError);
    EXPECT_THROW((void)cache.get(std::string(251, 'k')), pcc::CacheError);
}

TEST_F(Fixture, EraseRemovesOnlyExistingKeys) {
    auto cache = make();
    cache.put("a", "1", 1'000);
    EXPECT_TRUE(cache.erase("a"));
    EXPECT_FALSE(cache.erase("a"));
    EXPECT_FALSE(cache.ttl_remaining("a"));
    EXPECT_EQ(cache.stats().deletes, 1U);
}

TEST_F(Fixture, ShardCountIsPowerOfTwoAndShrinksForTinyCaches) {
    EXPECT_EQ(make(1'000, 12).shard_count(), 16U);
    EXPECT_EQ(make(4, 16).shard_count(), 2U);
    EXPECT_THROW(make(0, 4), pcc::CacheError);
}

TEST_F(Fixture, GetOrLoadCachesTheLoadedValue) {
    auto cache = make();
    int calls = 0;
    const auto loader = [&](std::string_view key) {
        ++calls;
        return "loaded:" + std::string(key);
    };
    EXPECT_EQ(cache.get_or_load("sku-9", loader), "loaded:sku-9");
    EXPECT_EQ(cache.get_or_load("sku-9", loader), "loaded:sku-9");
    EXPECT_EQ(calls, 1);
}

TEST_F(Fixture, LoaderFailurePropagatesAndIsNotCached) {
    auto cache = make();
    int calls = 0;
    const auto failing = [&](std::string_view) -> std::string {
        ++calls;
        throw std::runtime_error("catalogue DB timeout");
    };
    EXPECT_THROW((void)cache.get_or_load("sku-1", failing), std::runtime_error);
    EXPECT_THROW((void)cache.get_or_load("sku-1", failing), std::runtime_error);
    EXPECT_EQ(calls, 2);
    EXPECT_EQ(cache.stats().load_failures, 2U);
    EXPECT_EQ(cache.get_or_load("sku-1", [](std::string_view) { return std::string("ok"); }), "ok");
}

TEST(ShardedCacheConcurrency, SingleFlightCallsTheLoaderOnce) {
    CacheConfig config;
    config.capacity = 100;
    ShardedCache cache(config);
    std::atomic<int> calls{0};
    constexpr int kThreads = 16;
    std::latch start(kThreads);
    const auto slow_loader = [&](std::string_view) {
        calls.fetch_add(1);
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        return std::string("best-seller");
    };
    std::vector<std::string> results(kThreads);
    {
        std::vector<std::jthread> threads;
        for (int t = 0; t < kThreads; ++t) {
            threads.emplace_back([&, t] {
                start.arrive_and_wait();
                results[static_cast<std::size_t>(t)] = cache.get_or_load("sku-hot", slow_loader);
            });
        }
    }
    EXPECT_EQ(calls.load(), 1);
    for (const auto& r : results) {
        EXPECT_EQ(r, "best-seller");
    }
    EXPECT_EQ(cache.stats().coalesced_loads + cache.stats().hits + 1, kThreads);
}

TEST(ShardedCacheConcurrency, ParallelReadersAndWritersKeepStatsConsistent) {
    CacheConfig config;
    config.capacity = 500;
    config.shards = 8;
    ShardedCache cache(config);
    constexpr int kThreads = 8;
    constexpr int kOps = 5'000;
    {
        std::vector<std::jthread> threads;
        for (int t = 0; t < kThreads; ++t) {
            threads.emplace_back([&, t] {
                for (int i = 0; i < kOps; ++i) {
                    const std::string key = "sku-" + std::to_string((i * 7 + t) % 2'000);
                    if (i % 3 == 0) {
                        cache.put(key, "v" + std::to_string(i));
                    } else if (i % 17 == 0) {
                        cache.erase(key);
                    } else {
                        (void)cache.get(key);
                    }
                }
            });
        }
    }
    const auto stats = cache.stats();
    std::uint64_t gets = 0;
    for (int i = 0; i < kOps; ++i) {
        gets += (i % 3 != 0 && i % 17 != 0) ? 1U : 0U;
    }
    EXPECT_EQ(stats.hits + stats.misses, gets * kThreads);
    EXPECT_LE(stats.entries, 500U + 8U);  // per-shard capacity is rounded up
}

}  // namespace
