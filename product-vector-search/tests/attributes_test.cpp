#include "pvs/attributes.hpp"

#include <gtest/gtest.h>

#include <stdexcept>

#include "pvs/rng.hpp"

namespace pvs {
namespace {

AttributeTable sample_table() {
    AttributeTable table;
    table.put(0, {1, 5, 1000, true});
    table.put(1, {1, 70, 2500, false});
    table.put(2, {2, 5, 2500, true});
    table.put(3, {2, 119, 9999, true});
    return table;
}

using Slots = std::vector<NodeId>;

TEST(Filter, EmptyFilterMatchesEveryLiveRow) {
    auto table = sample_table();
    EXPECT_TRUE(Filter{}.empty());
    EXPECT_EQ(CompiledFilter(table, {}).matches(), (Slots{0, 1, 2, 3}));
    table.kill(2);
    EXPECT_EQ(CompiledFilter(table, {}).matches(), (Slots{0, 1, 3}));
}

TEST(Filter, CombinesConditions) {
    const auto table = sample_table();
    Filter filter;
    filter.category = 2;
    EXPECT_EQ(CompiledFilter(table, filter).matches(), (Slots{2, 3}));
    filter.brands = {5, 70};
    EXPECT_EQ(CompiledFilter(table, filter).matches(), (Slots{2}));
    filter.category.reset();
    EXPECT_EQ(CompiledFilter(table, filter).matches(), (Slots{0, 1, 2}));
    filter.in_stock_only = true;
    EXPECT_EQ(CompiledFilter(table, filter).matches(), (Slots{0, 2}));
}

TEST(Filter, PriceBoundsAreInclusive) {
    const auto table = sample_table();
    Filter filter;
    filter.min_price_pence = 1000;
    filter.max_price_pence = 2500;
    EXPECT_EQ(CompiledFilter(table, filter).matches(), (Slots{0, 1, 2}));
    filter.min_price_pence = 2501;
    EXPECT_THROW(CompiledFilter(table, filter), std::invalid_argument);
}

TEST(Filter, BrandsBeyondTheLargestAskedForDoNotMatch) {
    const auto table = sample_table();
    Filter filter;
    filter.brands = {5};  // one 64-bit word; brands 70 and 119 fall outside it
    EXPECT_EQ(CompiledFilter(table, filter).matches(), (Slots{0, 2}));
}

TEST(Filter, SelectivityEstimateIsCloseOnALargeTable) {
    AttributeTable table;
    Rng rng(1);
    for (NodeId i = 0; i < 50'000; ++i) {
        table.put(i, {static_cast<std::uint16_t>(rng.uniform() < 0.05 ? 1 : 0), 0, 100, true});
    }
    Filter filter;
    filter.category = 1;
    const CompiledFilter accept(table, filter);
    EXPECT_NEAR(accept.estimate_selectivity(), 0.05, 0.02);
    EXPECT_DOUBLE_EQ(accept.estimate_selectivity(1'000'000),
                     static_cast<double>(accept.matches().size()) / 50'000.0);
}

TEST(Filter, SelectivityOfAnEmptyTableIsZero) {
    const AttributeTable table;
    EXPECT_DOUBLE_EQ(CompiledFilter(table, {}).estimate_selectivity(), 0.0);
}

TEST(AttributeTable, RejectsNegativePricesAndGaps) {
    AttributeTable table;
    EXPECT_THROW(table.put(0, {0, 0, -1, true}), std::invalid_argument);
    EXPECT_EQ(table.size(), 0U);
    EXPECT_THROW(table.put(1, {}), std::invalid_argument);
}

}  // namespace
}  // namespace pvs
