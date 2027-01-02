#include "disclosure/minhash.hpp"

#include <gtest/gtest.h>

#include <cmath>
#include <numeric>

#include "disclosure/text.hpp"

namespace disclosure {
namespace {

/// Two sets of `size` items sharing `shared` of them.
std::pair<std::vector<std::uint64_t>, std::vector<std::uint64_t>> sets(std::size_t size,
                                                                       std::size_t shared,
                                                                       std::uint64_t salt) {
    std::vector<std::uint64_t> a(size);
    std::vector<std::uint64_t> b(size);
    for (std::size_t i = 0; i < size; ++i) {
        a[i] = combine(salt, i + 1);
        b[i] = i < shared ? a[i] : combine(salt + 7919, i + 1);
    }
    return {a, b};
}

using Sketch = Signature (*)(std::span<const std::uint64_t>) noexcept;
class SketchTest : public ::testing::TestWithParam<std::tuple<Sketch, std::size_t>> {};

TEST_P(SketchTest, EstimateIsCloseAndUnbiased) {
    const auto [sketch, size] = GetParam();
    const auto shared = size * 4 / 5;
    const auto truth = static_cast<double>(shared) / static_cast<double>(2 * size - shared);
    double total = 0;
    constexpr int kRounds = 300;
    for (int i = 0; i < kRounds; ++i) {
        const auto [a, b] = sets(size, shared, static_cast<std::uint64_t>(i) * 31 + 5);
        total += estimate_similarity(sketch(a), sketch(b));
    }
    EXPECT_NEAR(total / kRounds, truth, 0.025);
}
// Ten items leave most of the 128 slots empty, which is where careless filling goes wrong.
INSTANTIATE_TEST_SUITE_P(Both, SketchTest,
                         ::testing::Combine(::testing::Values(&one_permutation_signature,
                                                              &classic_signature),
                                            ::testing::Values(10, 60, 400)));

TEST(MinhashTest, NothingIsNotSimilarToNothing) {
    EXPECT_DOUBLE_EQ(
        estimate_similarity(one_permutation_signature({}), one_permutation_signature({})), 0.0);
}

TEST(BandingTest, KeepsItsPromiseAndIsAsStrictAsItCanBe) {
    for (const double threshold : {0.5, 0.6, 0.75, 0.9}) {
        const auto chosen = choose_banding(threshold, 0.999);
        EXPECT_GE(catch_probability(threshold, chosen), 0.999);
        const Banding stricter{128 / (chosen.rows + 1), chosen.rows + 1};
        EXPECT_LT(catch_probability(threshold, stricter), 0.999);
    }
    EXPECT_EQ(choose_banding(0.01, 0.999).rows, 1U);
    EXPECT_THROW((void)choose_banding(0.0, 0.9), std::invalid_argument);
    EXPECT_THROW((void)choose_banding(0.5, 1.0), std::invalid_argument);
}

TEST(CandidatesTest, SameAnswerOnAnyNumberOfThreads) {
    std::vector<Signature> signatures;
    for (std::uint64_t i = 0; i < 150; ++i) {
        const auto [a, b] = sets(50, 45, i * 101);
        signatures.push_back(one_permutation_signature(a));
        signatures.push_back(one_permutation_signature(b));
    }
    const auto one = candidate_pairs(signatures, {32, 4}, 1);
    EXPECT_EQ(one, candidate_pairs(signatures, {32, 4}, 7));
    EXPECT_GE(one.size(), 148U);
    for (const auto& [a, b] : one) EXPECT_LT(a, b);
}

TEST(CandidatesTest, EmptyTextsAreNeverPaired) {
    const std::vector<Signature> signatures(3, one_permutation_signature({}));
    EXPECT_TRUE(candidate_pairs(signatures, {32, 4}, 2).empty());
}

}  // namespace
}  // namespace disclosure
