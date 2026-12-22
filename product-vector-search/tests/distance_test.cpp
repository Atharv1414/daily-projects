#include "pvs/distance.hpp"

#include <gtest/gtest.h>

#include <atomic>
#include <cmath>
#include <limits>
#include <stdexcept>

#include "fixtures.hpp"
#include "pvs/parallel.hpp"
#include "pvs/quantizer.hpp"

namespace pvs {
namespace {

class SquaredL2 : public ::testing::TestWithParam<std::size_t> {};

TEST_P(SquaredL2, MatchesTheObviousLoop) {
    Rng rng(GetParam());
    const auto a = test::random_vector(GetParam(), rng);
    const auto b = test::random_vector(GetParam(), rng);
    double expected = 0.0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        const double diff = static_cast<double>(a[i]) - static_cast<double>(b[i]);
        expected += diff * diff;
    }
    EXPECT_NEAR(static_cast<double>(squared_l2(a.data(), b.data(), a.size())), expected,
                1e-5 * (1.0 + expected));
    EXPECT_FLOAT_EQ(squared_l2(a.data(), a.data(), a.size()), 0.0F);
}
// Below, at and just past the 16-lane block, where a tail loop goes wrong.
INSTANTIATE_TEST_SUITE_P(Dimensions, SquaredL2, ::testing::Values(1, 3, 15, 16, 17, 31, 32, 96));

TEST(Normalise, GivesUnitLengthAndRejectsVectorsWithNoDirection) {
    std::vector<float> v{3.0F, 4.0F};
    ASSERT_TRUE(normalise(v));
    EXPECT_FLOAT_EQ(v[0], 0.6F);
    EXPECT_FLOAT_EQ(v[1], 0.8F);

    std::vector<float> zero(4, 0.0F);
    EXPECT_FALSE(normalise(zero));
    std::vector<float> broken{1.0F, std::numeric_limits<float>::quiet_NaN()};
    EXPECT_FALSE(normalise(broken));
    std::vector<float> endless{1.0F, std::numeric_limits<float>::infinity()};
    EXPECT_FALSE(normalise(endless));
    EXPECT_FLOAT_EQ(endless[0], 1.0F);
}

TEST(VectorSet, ChecksDimensions) {
    EXPECT_THROW(VectorSet(0), std::invalid_argument);
    VectorSet set(3);
    const std::vector<float> wrong{1.0F, 2.0F};
    const std::vector<float> right{1.0F, 2.0F, 3.0F};
    EXPECT_THROW(set.push_back(wrong), std::invalid_argument);
    set.push_back(right);
    EXPECT_EQ(set.size(), 1U);
    EXPECT_THROW(set.assign(1, right), std::invalid_argument);
}

TEST(ScalarQuantizer, RoundTripsWithinHalfAStep) {
    const auto set = test::random_set(500, 32, 1);
    const auto quantizer = ScalarQuantizer::fit(set);
    std::vector<std::uint8_t> code(32);
    quantizer.encode(set.view(7), code);
    for (std::size_t i = 0; i < 32; ++i) {
        const float x = set.row(7)[i];
        const float top = quantizer.low() + 255.0F * quantizer.step();
        if (x > quantizer.low() && x < top) {
            EXPECT_NEAR(quantizer.decode(code[i]), x, 0.5001F * quantizer.step());
        }
    }
}

TEST(ScalarQuantizer, ClampsValuesOutsideTheGrid) {
    const ScalarQuantizer quantizer(-1.0F, 2.0F / 255.0F);
    const std::vector<float> extremes{-50.0F, 50.0F};
    std::vector<std::uint8_t> code(2);
    quantizer.encode(extremes, code);
    EXPECT_EQ(code[0], 0);
    EXPECT_EQ(code[1], 255);
}

TEST(ScalarQuantizer, CodeDistanceIsProportionalToRealDistance) {
    const auto set = test::random_set(200, 64, 2);
    const auto quantizer = ScalarQuantizer::fit(set);
    CodeSet codes(64, quantizer);
    for (NodeId i = 0; i < set.size(); ++i) {
        codes.put(i, set.view(i));
    }
    const double scale =
        static_cast<double>(quantizer.step()) * static_cast<double>(quantizer.step());
    for (NodeId i = 1; i < set.size(); ++i) {
        const double exact = static_cast<double>(squared_l2(set.row(0), set.row(i), 64));
        const double rough =
            scale * static_cast<double>(squared_l2_codes(codes.row(0), codes.row(i), 64));
        EXPECT_NEAR(rough, exact, 0.05 * exact);
    }
}

TEST(ScalarQuantizer, FitsIdenticalValuesWithoutDividingByZero) {
    VectorSet flat(4);
    flat.push_back(std::vector<float>(4, 0.5F));
    EXPECT_GT(ScalarQuantizer::fit(flat).step(), 0.0F);
}

TEST(ParallelFor, RunsEveryIndexOnceAndPassesExceptionsOn) {
    std::vector<std::atomic<int>> runs(1000);
    parallel_for(0, runs.size(), 4, [&](std::size_t i, unsigned) { ++runs[i]; }, 7);
    for (const auto& count : runs) {
        EXPECT_EQ(count.load(), 1);
    }
    EXPECT_THROW(parallel_for(0, 1000, 4,
                              [](std::size_t i, unsigned) {
                                  if (i == 500) {
                                      throw std::runtime_error("stop");
                                  }
                              }),
                 std::runtime_error);
}

}  // namespace
}  // namespace pvs
