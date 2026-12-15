#include "hyd/sparse_ldl.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <numeric>

#include "hyd/generator.hpp"
#include "hyd/locator.hpp"
#include "hyd/rng.hpp"

namespace hyd {
namespace {

using Edges = std::vector<std::pair<std::size_t, std::size_t>>;

struct RandomSystem {
    std::size_t n;
    Edges edges;
    std::vector<double> diagonal, off_diagonal, rhs;

    RandomSystem(std::size_t size, std::size_t edge_count, std::uint64_t seed) : n(size) {
        Rng rng(seed);
        diagonal.assign(n, 0.1);
        for (std::size_t e = 0; e < edge_count; ++e) {
            const auto a = rng.below(n);
            const auto b = rng.below(n);
            if (a == b) continue;
            const double weight = std::pow(10.0, rng.uniform(-3.0, 3.0));
            edges.emplace_back(a, b);  // repeats happen and must add up
            off_diagonal.push_back(-weight);
            diagonal[a] += weight;
            diagonal[b] += weight;
        }
        for (std::size_t i = 0; i < n; ++i) rhs.push_back(rng.uniform(-5.0, 5.0));
    }

    [[nodiscard]] std::vector<double> dense_solution() const {
        Matrix a(n, n);
        for (std::size_t i = 0; i < n; ++i) a(i, i) = diagonal[i];
        for (std::size_t e = 0; e < edges.size(); ++e) {
            a(edges[e].first, edges[e].second) += off_diagonal[e];
            a(edges[e].second, edges[e].first) += off_diagonal[e];
        }
        const auto lower = cholesky(a);
        auto x = rhs;
        forward_substitute(lower, x);
        for (std::size_t i = n; i-- > 0;) {
            for (std::size_t k = i + 1; k < n; ++k) x[i] -= lower(k, i) * x[k];
            x[i] /= lower(i, i);
        }
        return x;
    }
};

class LdlAgainstDense : public testing::TestWithParam<std::tuple<std::size_t, Ordering>> {};

TEST_P(LdlAgainstDense, SolvesRandomGraphLaplacians) {
    const auto [size, ordering] = GetParam();
    for (std::uint64_t seed = 1; seed <= 5; ++seed) {
        const RandomSystem system(size, size * 2, seed);
        SparseLdl ldl(size, system.edges, ordering);
        ldl.factor(system.diagonal, system.off_diagonal);
        auto x = system.rhs;
        ldl.solve(x);
        const auto expected = system.dense_solution();
        for (std::size_t i = 0; i < size; ++i) {
            EXPECT_NEAR(x[i], expected[i], 1e-8 * (1.0 + std::abs(expected[i])));
        }
    }
}

INSTANTIATE_TEST_SUITE_P(Sizes, LdlAgainstDense,
                         testing::Combine(testing::Values(1U, 2U, 7U, 40U, 120U),
                                          testing::Values(Ordering::Natural,
                                                          Ordering::MinimumDegree)));

TEST(SparseLdl, RefactorsWithNewValuesOnTheSamePattern) {
    const RandomSystem system(30, 60, 9);
    SparseLdl ldl(30, system.edges);
    ldl.factor(system.diagonal, system.off_diagonal);
    auto first = system.rhs;
    ldl.solve(first);

    auto doubled = system.diagonal;
    auto off = system.off_diagonal;
    for (auto& v : doubled) v *= 2.0;
    for (auto& v : off) v *= 2.0;
    ldl.factor(doubled, off);
    auto second = system.rhs;
    ldl.solve(second);
    for (std::size_t i = 0; i < 30; ++i) EXPECT_NEAR(second[i], first[i] / 2.0, 1e-9);

    ldl.factor(system.diagonal, system.off_diagonal);
    auto third = system.rhs;
    ldl.solve(third);
    EXPECT_EQ(third, first);
}

TEST(SparseLdl, ReportsTheRowThatMakesTheMatrixSingular) {
    SparseLdl ldl(3, Edges{{0, 1}});
    EXPECT_THROW(ldl.factor(std::vector{1.0, 1.0, 0.0}, std::vector{0.0}), SingularMatrix);
    EXPECT_THROW(ldl.factor(std::vector{1.0, 1.0, 1.0}, std::vector{-1.0}), SingularMatrix);
    EXPECT_NO_THROW(ldl.factor(std::vector{1.0, 2.0, 1.0}, std::vector{-1.0}));
}

TEST(SparseLdl, RejectsMalformedInput) {
    EXPECT_THROW(SparseLdl(2, Edges{{0, 2}}), std::invalid_argument);
    EXPECT_THROW(SparseLdl(2, Edges{{1, 1}}), std::invalid_argument);
    SparseLdl ldl(2, Edges{{0, 1}});
    EXPECT_THROW(ldl.factor(std::vector{1.0}, std::vector{0.0}), std::invalid_argument);
}

TEST(MinimumDegree, IsAPermutationAndEliminatesATreeWithoutFill) {
    Edges tree;
    for (std::size_t i = 1; i < 200; ++i) tree.emplace_back(i, (i - 1) / 3);
    auto order = minimum_degree_order(200, tree);
    std::ranges::sort(order);
    std::vector<SparseLdl::Index> all(200);
    std::iota(all.begin(), all.end(), 0U);
    EXPECT_EQ(order, all);
    EXPECT_EQ(SparseLdl(200, tree).factor_nonzeros(), tree.size());
}

TEST(MinimumDegree, CutsFillInOnAStreetGrid) {
    const auto net = make_grid(30, 30);
    Edges edges;
    for (const auto& link : net.links) edges.emplace_back(link.from, link.to);
    const SparseLdl natural(net.nodes.size(), edges, Ordering::Natural);
    const SparseLdl ordered(net.nodes.size(), edges, Ordering::MinimumDegree);
    EXPECT_LT(ordered.factor_nonzeros() * 3, natural.factor_nonzeros());
}

}  // namespace
}  // namespace hyd
