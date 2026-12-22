#include "pvs/ivf.hpp"

#include <gtest/gtest.h>

#include <stdexcept>

#include "fixtures.hpp"
#include "pvs/evaluation.hpp"

namespace pvs {
namespace {

AttributeTable plain_table(std::size_t rows) {
    AttributeTable table;
    for (NodeId i = 0; i < rows; ++i) {
        table.put(i, {static_cast<std::uint16_t>(i % 2), 0, 100, true});
    }
    return table;
}

TEST(TopK, KeepsTheNearestAndBreaksTiesOnId) {
    TopK top(2);
    top.offer({1.0F, 9});
    top.offer({1.0F, 4});
    top.offer({1.0F, 6});
    top.offer({3.0F, 1});
    EXPECT_EQ(top.take_sorted(), (std::vector<Neighbour>{{1.0F, 4}, {1.0F, 6}}));
    TopK none(0);
    none.offer({1.0F, 1});
    EXPECT_TRUE(none.take_sorted().empty());
}

TEST(Ivf, ProbingEveryListIsAnExactSearch) {
    const auto set = test::random_set(800, 12, 1);
    const auto table = plain_table(800);
    const IvfIndex index(set, {16, 4, 400, 1}, 2);
    Filter filter;
    filter.category = 1;
    const CompiledFilter accept(table, filter);
    TopK top(10);
    for (const NodeId id : accept.matches()) {
        top.offer({squared_l2(set.row(id), set.row(0), 12), id});
    }
    SearchCost cost;
    EXPECT_EQ(index.search(set.row(0), 10, 16, accept, cost), top.take_sorted());
    EXPECT_EQ(cost.distances, 16U + 400U);
}

TEST(Ivf, FewerProbesLookAtFewerVectors) {
    const auto set = test::random_set(800, 12, 2);
    const auto table = plain_table(800);
    const IvfIndex index(set, {16, 4, 800, 1}, 1);
    const CompiledFilter accept(table, {});
    SearchCost cost;
    EXPECT_EQ(index.search(set.row(0), 1, 2, accept, cost).front().id, 0U);
    EXPECT_LT(cost.distances, 500U);
}

TEST(Ivf, CopesWithMoreListsThanVectorsAndRejectsNone) {
    const auto set = test::random_set(5, 8, 3);
    EXPECT_EQ(IvfIndex(set, {64, 2, 10, 1}, 1).list_count(), 5U);
    EXPECT_THROW(IvfIndex(set, {0, 2, 10, 1}, 1), std::invalid_argument);
    EXPECT_THROW(IvfIndex(VectorSet(8), {4, 2, 10, 1}, 1), std::invalid_argument);
}

TEST(Evaluation, RecallCountsTrueHitsOnly) {
    const std::vector<Hit> truth{{1, 0.1F}, {2, 0.2F}, {3, 0.3F}, {4, 0.4F}};
    const std::vector<Hit> hits{{2, 0.2F}, {9, 0.25F}, {4, 0.4F}};
    EXPECT_DOUBLE_EQ(recall_of(hits, truth), 0.5);
    EXPECT_DOUBLE_EQ(recall_of({}, truth), 0.0);
    EXPECT_DOUBLE_EQ(recall_of({}, {}), 1.0);
}

TEST(Evaluation, PercentileIsNearestRank) {
    std::vector<double> values{5, 1, 4, 2, 3};
    EXPECT_DOUBLE_EQ(percentile(values, 0.5), 3.0);
    EXPECT_DOUBLE_EQ(percentile(values, 0.99), 5.0);
    EXPECT_DOUBLE_EQ(percentile(values, 0.0), 1.0);
    std::vector<double> empty;
    EXPECT_DOUBLE_EQ(percentile(empty, 0.5), 0.0);
}

}  // namespace
}  // namespace pvs
