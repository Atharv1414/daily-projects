#include <gtest/gtest.h>

#include "pcc/frequency_sketch.hpp"
#include "pcc/hash.hpp"
#include "pcc/random.hpp"

namespace {

using pcc::FrequencySketch;

TEST(FrequencySketch, EstimateNeverUndercountsBelowSaturation) {
    FrequencySketch sketch(1024, /*use_doorkeeper=*/false);
    for (std::uint64_t key = 0; key < 200; ++key) {
        const std::uint32_t count = static_cast<std::uint32_t>(key % 12);
        for (std::uint32_t i = 0; i < count; ++i) {
            sketch.increment(pcc::mix64(key));
        }
    }
    for (std::uint64_t key = 0; key < 200; ++key) {
        EXPECT_GE(sketch.estimate(pcc::mix64(key)), static_cast<std::uint32_t>(key % 12));
    }
}

TEST(FrequencySketch, CountersSaturateAtFifteen) {
    FrequencySketch sketch(64, false);
    for (int i = 0; i < 100; ++i) {
        sketch.increment(7);
    }
    EXPECT_EQ(sketch.estimate(7), FrequencySketch::kMaxCount);
}

TEST(FrequencySketch, AgingHalvesCountersAfterSampleSize) {
    FrequencySketch sketch(16, false);
    for (int i = 0; i < 12; ++i) {
        sketch.increment(99);
    }
    EXPECT_EQ(sketch.estimate(99), 12U);
    // Flood with other keys until one reset happens.
    pcc::Rng rng(1);
    while (sketch.resets() == 0) {
        sketch.increment(rng.next());
    }
    EXPECT_LE(sketch.estimate(99), 8U);  // 12 halved is 6, plus possible collisions
    EXPECT_GE(sketch.estimate(99), 6U);
}

TEST(FrequencySketch, DoorkeeperAbsorbsFirstSighting) {
    FrequencySketch sketch(1024, true);
    EXPECT_EQ(sketch.estimate(42), 0U);
    sketch.increment(42);
    EXPECT_EQ(sketch.estimate(42), 1U);  // doorkeeper bit only
    sketch.increment(42);
    sketch.increment(42);
    EXPECT_EQ(sketch.estimate(42), 3U);
}

TEST(FrequencySketch, WidthIsPowerOfTwoAndMemoryIsSmall) {
    FrequencySketch sketch(100'000);
    EXPECT_EQ(sketch.width(), 131'072U);
    // 4 rows x 131072 counters x 4 bits = 256 KiB, plus a 32 KiB doorkeeper.
    EXPECT_EQ(sketch.memory_bytes(), 262'144U + 32'768U);
}

TEST(Rng, IsDeterministicForASeed) {
    pcc::Rng a(123);
    pcc::Rng b(123);
    pcc::Rng c(124);
    bool differs = false;
    for (int i = 0; i < 100; ++i) {
        const auto x = a.next();
        EXPECT_EQ(x, b.next());
        differs = differs || x != c.next();
    }
    EXPECT_TRUE(differs);
}

TEST(Zipf, RankZeroIsMostPopularAndMassSumsToOne) {
    const pcc::ZipfSampler zipf(1000, 0.9);
    double total = 0.0;
    for (std::size_t r = 0; r < zipf.size(); ++r) {
        total += zipf.probability(r);
    }
    EXPECT_NEAR(total, 1.0, 1e-9);
    EXPECT_GT(zipf.probability(0), zipf.probability(1));

    pcc::Rng rng(5);
    std::vector<int> counts(1000, 0);
    for (int i = 0; i < 200'000; ++i) {
        ++counts[zipf.sample(rng)];
    }
    EXPECT_NEAR(counts[0] / 200'000.0, zipf.probability(0), 0.01);
    EXPECT_GT(counts[0], counts[10]);
}

TEST(Zipf, RejectsBadArguments) {
    EXPECT_THROW(pcc::ZipfSampler(0, 1.0), std::invalid_argument);
    EXPECT_THROW(pcc::ZipfSampler(10, -1.0), std::invalid_argument);
}

}  // namespace
