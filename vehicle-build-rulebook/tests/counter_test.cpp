#include "buildbook/counter.hpp"

#include <gtest/gtest.h>

#include <map>

#include "buildbook/analysis.hpp"
#include "buildbook/dimacs.hpp"
#include "buildbook/parser.hpp"
#include "support.hpp"

namespace buildbook {
namespace {

TEST(Counter, AgreesWithBruteForceWithEveryShortcutOnAndOff) {
    for (std::uint64_t seed = 0; seed < 200; ++seed) {
        const Cnf cnf = random_3sat(10, 8 + seed % 30, seed);
        const std::size_t expected = testing::all_models(cnf).size();
        for (const bool components : {true, false}) {
            for (const bool cache : {true, false}) {
                CountOptions options;
                options.components = components;
                options.cache = cache;
                ASSERT_EQ(count_models(cnf, {}, options).total(), expected)
                    << seed << components << cache;
            }
        }
    }
}

TEST(Counter, HistogramSplitsSolutionsByWeight) {
    const Cnf cnf = random_3sat(8, 14, 3);
    const std::vector<std::int64_t> weights{0, 3, 1, 4, 1, 5, 9, 2};
    std::map<std::size_t, std::uint64_t> expected;
    for (const std::uint32_t bits : testing::all_models(cnf)) {
        std::size_t w = 0;
        for (std::size_t v = 0; v < 8; ++v) {
            if (((bits >> v) & 1U) != 0) w += static_cast<std::size_t>(weights[v]);
        }
        ++expected[w];
    }
    const Histogram h = *count_models(cnf, weights).histogram;
    for (std::size_t w = 0; w < h.size(); ++w) {
        EXPECT_EQ(h[w], expected.contains(w) ? expected[w] : 0U) << w;
    }
}

TEST(Counter, VehiclesMatchBruteForceIncludingMassLimits) {
    std::size_t with_limits = 0;
    for (std::uint64_t seed = 300; seed < 400; ++seed) {
        const Rulebook book = testing::random_book(seed, 4);
        const std::vector<Selection> vehicles = testing::all_vehicles(book, testing::kDay);
        const CountResult got = count_vehicles(book, testing::kDay);
        ASSERT_EQ(got.total(), vehicles.size()) << seed;
        std::vector<std::uint64_t> by_mass(200, 0);
        for (const Selection& s : vehicles) ++by_mass[static_cast<std::size_t>(mass_of(book, s))];
        for (std::size_t m = 0; m < got.histogram->size(); ++m)
            ASSERT_EQ((*got.histogram)[m], by_mass[m]);
        with_limits += book.to_text().find("mass <=") != std::string::npos ? 1U : 0U;
    }
    EXPECT_GT(with_limits, 10U);
}

TEST(Counter, FixedOptionsOnTheSampleAddUpToTheWhole) {
    // Count vans per body by adding a rule. The parts must add up to the total.
    const std::string path = std::string(BUILDBOOK_DATA_DIR) + "/harrock_carrier.rules";
    const Rulebook book = load_rulebook(path);
    std::uint64_t sum = 0;
    for (const OptionId body : book.families[0].options) {
        Rulebook one = load_rulebook(path);
        one.rules.push_back({"ONLY", "test", Expr::pick(body), {}, {}});
        sum += count_vehicles(one, testing::kDay).total();
    }
    EXPECT_EQ(sum, count_vehicles(book, testing::kDay).total());
}

TEST(Counter, GivesUpAtItsLimit) {
    CountOptions options;
    options.max_decisions = 3;
    EXPECT_FALSE(count_models(random_3sat(30, 40, 1), {}, options).histogram.has_value());
}

TEST(Counter, RefusesToWrapAround) {
    Cnf cnf;
    cnf.vars = 64;
    EXPECT_THROW((void)count_models(cnf), std::overflow_error);
    cnf.vars = 63;
    EXPECT_EQ(count_models(cnf).total(), std::uint64_t{1} << 63U);
}

TEST(Counter, NoSolutionsMeansZero) {
    Cnf cnf;
    cnf.vars = 1;
    cnf.add({Lit(0)});
    cnf.add({~Lit(0)});
    EXPECT_EQ(count_models(cnf).total(), 0U);
}

}  // namespace
}  // namespace buildbook
