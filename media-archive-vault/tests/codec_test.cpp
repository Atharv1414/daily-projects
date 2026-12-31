/// Encoding and reconstruction, including every pattern of loss a 4+3 stripe can
/// suffer, which is the closest thing to a proof the code is right.

#include "vault/codec.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <bit>
#include <numeric>
#include <random>
#include <vector>

#include "vault/media.hpp"

namespace {

std::vector<std::uint8_t> pattern(std::size_t size, std::uint64_t seed) {
    std::vector<std::uint8_t> out(size);
    std::mt19937_64 rng(seed);
    for (auto& byte : out) {
        byte = static_cast<std::uint8_t>(rng() & 0xFFU);
    }
    return out;
}

vault::ReedSolomon codec(std::size_t k, std::size_t m) {
    auto created = vault::ReedSolomon::create(k, m);
    EXPECT_TRUE(created.ok()) << created.error().describe();
    return std::move(created).take();
}

TEST(Codec, RejectsImpossibleParameters) {
    EXPECT_FALSE(vault::ReedSolomon::create(0, 2).ok());
    EXPECT_FALSE(vault::ReedSolomon::create(4, 0).ok());
    EXPECT_FALSE(vault::ReedSolomon::create(250, 10).ok());
    EXPECT_TRUE(vault::ReedSolomon::create(1, 2).ok());  // three-way replication
}

TEST(Codec, SplitKeepsTheDataShardsLiteral) {
    const auto rs = codec(4, 2);
    const auto data = pattern(4 * 16, 1);
    auto stripe = rs.split(data, 16);
    ASSERT_TRUE(stripe.ok());
    for (std::size_t i = 0; i < 4; ++i) {
        const std::vector<std::uint8_t> expected(
            data.begin() + static_cast<std::ptrdiff_t>(i * 16),
            data.begin() + static_cast<std::ptrdiff_t>((i + 1) * 16));
        EXPECT_EQ(stripe.value().shards[i], expected);
    }
}

TEST(Codec, SplitPadsAShortTail) {
    const auto rs = codec(4, 2);
    const auto data = pattern(37, 2);
    auto stripe = rs.split(data, 16);
    ASSERT_TRUE(stripe.ok());
    EXPECT_EQ(stripe.value().shards[2][5], 0);  // byte 37 onwards is padding
    auto joined = rs.join(stripe.value(), data.size());
    ASSERT_TRUE(joined.ok());
    EXPECT_EQ(joined.value(), data);
}

TEST(Codec, SplitRefusesOversizedData) {
    const auto rs = codec(4, 2);
    EXPECT_FALSE(rs.split(pattern(100, 3), 16).ok());
    EXPECT_FALSE(rs.split(pattern(10, 3), 0).ok());
}

TEST(Codec, ParityIsDeterministic) {
    const auto rs = codec(8, 4);
    const auto data = pattern(8 * 64, 4);
    auto first = rs.split(data, 64);
    auto second = rs.split(data, 64);
    ASSERT_TRUE(first.ok() && second.ok());
    vault::Stripe a = std::move(first).take();
    vault::Stripe b = std::move(second).take();
    ASSERT_TRUE(rs.encode(a).ok());
    ASSERT_TRUE(rs.encode(b).ok());
    EXPECT_EQ(a.shards, b.shards);
}

TEST(Codec, EncodeNeedsEveryDataShard) {
    const auto rs = codec(4, 2);
    auto stripe = rs.split(pattern(64, 5), 16);
    ASSERT_TRUE(stripe.ok());
    vault::Stripe shards = std::move(stripe).take();
    shards.present[1] = false;
    const auto status = rs.encode(shards);
    EXPECT_FALSE(status.ok());
    EXPECT_EQ(status.error().code, vault::ErrorCode::kInvalidArgument);
}

TEST(Codec, SurvivesEveryPatternOfUpToThreeLosses) {
    const auto rs = codec(4, 3);
    const auto data = pattern(4 * 32, 6);
    auto built = rs.split(data, 32);
    ASSERT_TRUE(built.ok());
    vault::Stripe original = std::move(built).take();
    ASSERT_TRUE(rs.encode(original).ok());

    int cases = 0;
    for (unsigned mask = 0; mask < (1U << 7); ++mask) {
        const int lost = static_cast<int>(std::popcount(mask));
        if (lost == 0 || lost > 3) {
            continue;
        }
        vault::Stripe damaged = original;
        for (std::size_t i = 0; i < 7; ++i) {
            if ((mask & (1U << i)) != 0) {
                damaged.present[i] = false;
                std::fill(damaged.shards[i].begin(), damaged.shards[i].end(), std::uint8_t{0xAA});
            }
        }
        const auto status = rs.reconstruct(damaged);
        ASSERT_TRUE(status.ok()) << "mask " << mask << ": " << status.error().describe();
        EXPECT_EQ(damaged.shards, original.shards) << "mask " << mask;
        ++cases;
    }
    EXPECT_EQ(cases, 63);  // all subsets of size 1, 2 or 3
}

TEST(Codec, RefusesWhenTooManyShardsAreGone) {
    const auto rs = codec(4, 2);
    auto built = rs.split(pattern(128, 7), 32);
    ASSERT_TRUE(built.ok());
    vault::Stripe stripe = std::move(built).take();
    ASSERT_TRUE(rs.encode(stripe).ok());
    stripe.present[0] = false;
    stripe.present[1] = false;
    stripe.present[2] = false;
    const auto status = rs.reconstruct(stripe);
    ASSERT_FALSE(status.ok());
    EXPECT_EQ(status.error().code, vault::ErrorCode::kTooManyMissing);
}

TEST(Codec, ReconstructIsANoOpOnAWholeStripe) {
    const auto rs = codec(6, 3);
    auto built = rs.split(pattern(6 * 48, 8), 48);
    ASSERT_TRUE(built.ok());
    vault::Stripe stripe = std::move(built).take();
    ASSERT_TRUE(rs.encode(stripe).ok());
    const auto before = stripe.shards;
    ASSERT_TRUE(rs.reconstruct(stripe).ok());
    EXPECT_EQ(stripe.shards, before);
}

TEST(Codec, LosingOnlyParityIsReEncoded) {
    const auto rs = codec(5, 3);
    auto built = rs.split(pattern(5 * 40, 9), 40);
    ASSERT_TRUE(built.ok());
    vault::Stripe stripe = std::move(built).take();
    ASSERT_TRUE(rs.encode(stripe).ok());
    const auto before = stripe.shards;
    for (std::size_t i = 5; i < 8; ++i) {
        stripe.present[i] = false;
        stripe.shards[i].assign(40, 0);
    }
    ASSERT_TRUE(rs.reconstruct(stripe).ok());
    EXPECT_EQ(stripe.shards, before);
    EXPECT_EQ(stripe.count_present(), 8U);
}

TEST(Codec, VerifyDetectsATamperedDataShard) {
    const auto rs = codec(4, 2);
    auto built = rs.split(pattern(4 * 32, 10), 32);
    ASSERT_TRUE(built.ok());
    vault::Stripe stripe = std::move(built).take();
    ASSERT_TRUE(rs.encode(stripe).ok());
    auto good = rs.verify(stripe);
    ASSERT_TRUE(good.ok());
    EXPECT_TRUE(good.value());

    stripe.shards[1][0] = static_cast<std::uint8_t>(stripe.shards[1][0] ^ 0x01U);
    auto bad = rs.verify(stripe);
    ASSERT_TRUE(bad.ok());
    EXPECT_FALSE(bad.value());
}

TEST(Codec, VerifyNeedsACompleteStripe) {
    const auto rs = codec(4, 2);
    auto built = rs.split(pattern(128, 11), 32);
    ASSERT_TRUE(built.ok());
    vault::Stripe stripe = std::move(built).take();
    ASSERT_TRUE(rs.encode(stripe).ok());
    stripe.present[0] = false;
    EXPECT_FALSE(rs.verify(stripe).ok());
}

TEST(Codec, RejectsStripesOfTheWrongShape) {
    const auto rs = codec(4, 2);
    vault::Stripe stripe;
    stripe.shards.assign(3, std::vector<std::uint8_t>(16, 0));
    stripe.present.assign(3, true);
    EXPECT_FALSE(rs.encode(stripe).ok());

    vault::Stripe ragged = rs.make_stripe(16);
    ragged.shards[2].resize(8);
    EXPECT_FALSE(rs.reconstruct(ragged).ok());
}

TEST(Codec, MissingListsTheAbsentShards) {
    const auto rs = codec(3, 2);
    vault::Stripe stripe = rs.make_stripe(8);
    stripe.present[1] = true;
    stripe.present[4] = true;
    const std::vector<std::size_t> expected{0, 2, 3};
    EXPECT_EQ(stripe.missing(), expected);
    EXPECT_EQ(stripe.count_present(), 2U);
    EXPECT_EQ(stripe.shard_size(), 8U);
}

TEST(Codec, JoinRefusesAnAbsentDataShard) {
    const auto rs = codec(3, 2);
    vault::Stripe stripe = rs.make_stripe(8);
    const auto joined = rs.join(stripe, 12);
    ASSERT_FALSE(joined.ok());
    EXPECT_EQ(joined.error().code, vault::ErrorCode::kTooManyMissing);
    EXPECT_FALSE(rs.join(stripe, 1000).ok());
}

TEST(Codec, ReplicationIsTheSpecialCaseOfKEqualsOne) {
    const auto rs = codec(1, 2);
    const auto data = pattern(64, 12);
    auto built = rs.split(data, 64);
    ASSERT_TRUE(built.ok());
    vault::Stripe stripe = std::move(built).take();
    ASSERT_TRUE(rs.encode(stripe).ok());
    // Every parity shard of a 1+m code is a plain copy of the data.
    EXPECT_EQ(stripe.shards[1], stripe.shards[0]);
    EXPECT_EQ(stripe.shards[2], stripe.shards[0]);
}

TEST(Codec, WorksOnMediaShapedBytesNotJustRandomOnes) {
    const auto rs = codec(8, 4);
    const auto data = vault::synthetic_programme(vault::ProgrammeSpec{5, 8 * 1024, 1024, 4});
    auto built = rs.split(data, 1024);
    ASSERT_TRUE(built.ok());
    vault::Stripe stripe = std::move(built).take();
    ASSERT_TRUE(rs.encode(stripe).ok());
    for (std::size_t i : {0U, 3U, 7U, 9U}) {
        stripe.present[i] = false;
    }
    ASSERT_TRUE(rs.reconstruct(stripe).ok());
    auto joined = rs.join(stripe, data.size());
    ASSERT_TRUE(joined.ok());
    EXPECT_EQ(joined.value(), data);
}

TEST(Media, GeneratorIsDeterministicAndShaped) {
    const vault::ProgrammeSpec spec{42, 40 * 1024, 8 * 1024, 4};
    const auto a = vault::synthetic_programme(spec);
    const auto b = vault::synthetic_programme(spec);
    EXPECT_EQ(a, b);
    EXPECT_EQ(a.size(), spec.bytes);
    EXPECT_NE(a, vault::synthetic_programme(vault::ProgrammeSpec{43, 40 * 1024, 8 * 1024, 4}));
    // Delta frames leave long runs of zero, as real inter-frame data does.
    const auto zeros = static_cast<std::size_t>(std::count(a.begin(), a.end(), std::uint8_t{0}));
    EXPECT_GT(zeros, a.size() / 10);
    EXPECT_TRUE(vault::synthetic_programme(vault::ProgrammeSpec{1, 0, 1024, 4}).empty());
}

}  // namespace
