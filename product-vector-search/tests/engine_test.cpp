#include "pvs/engine.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <atomic>
#include <set>
#include <stdexcept>
#include <thread>

#include "fixtures.hpp"

namespace pvs {
namespace {

constexpr std::size_t kDim = 16;

SearchEngine loaded(std::size_t count, bool quantised = false) {
    SearchEngine engine(test::small_config(kDim, quantised));
    engine.bulk_load(test::random_products(count, kDim, 21), 2);
    return engine;
}

std::set<ProductId> ids_of(const SearchResponse& response) {
    std::set<ProductId> out;
    for (const Hit& hit : response.hits) {
        out.insert(hit.id);
    }
    return out;
}

TEST(Planner, FollowsSelectivity) {
    const PlannerCosts costs;
    EXPECT_EQ(choose_plan(100'000, 1.0, 64, costs).strategy, Strategy::Navigate);
    EXPECT_EQ(choose_plan(100'000, 0.8, 64, costs).strategy, Strategy::Navigate);
    EXPECT_EQ(choose_plan(100'000, 0.1, 64, costs).strategy, Strategy::TwoHop);
    EXPECT_EQ(choose_plan(100'000, 0.002, 64, costs).strategy, Strategy::Exact);
}

TEST(Planner, ScansWhenTheCatalogueIsSmallOrNothingMatches) {
    const PlannerCosts costs;
    EXPECT_EQ(choose_plan(500, 1.0, 64, costs).strategy, Strategy::Exact);
    EXPECT_EQ(choose_plan(100'000, 0.0, 64, costs).strategy, Strategy::Exact);
    EXPECT_EQ(choose_plan(0, 0.0, 64, costs).strategy, Strategy::Exact);
}

TEST(Planner, NeverPicksPostFilter) {
    for (double s = 0.0001; s <= 1.0; s *= 1.3) {
        const auto plan = choose_plan(1'000'000, s, 64, {});
        EXPECT_NE(plan.strategy, Strategy::PostFilter);
        EXPECT_GT(plan.nanoseconds, 0.0);
    }
}

class EveryStrategy : public ::testing::TestWithParam<std::tuple<Strategy, bool>> {};

TEST_P(EveryStrategy, ReturnsOnlyMatchesNearestFirst) {
    const auto [strategy, quantised] = GetParam();
    const auto engine = loaded(1200, quantised);
    Rng rng(3);
    Filter filter;
    filter.category = 2;
    filter.in_stock_only = true;
    for (int i = 0; i < 20; ++i) {
        const auto query = test::random_vector(kDim, rng);
        const auto response = engine.search({query, 10, 80, filter, strategy});
        EXPECT_LE(response.hits.size(), 10U);
        EXPECT_TRUE(
            std::is_sorted(response.hits.begin(), response.hits.end(),
                           [](const Hit& a, const Hit& b) { return a.distance < b.distance; }));
        for (const Hit& hit : response.hits) {
            const auto row = engine.find(hit.id);
            ASSERT_TRUE(row.has_value());
            EXPECT_EQ(row->category, 2);
            EXPECT_TRUE(row->in_stock);
        }
    }
}
INSTANTIATE_TEST_SUITE_P(All, EveryStrategy,
                         ::testing::Combine(::testing::Values(Strategy::Auto, Strategy::Exact,
                                                              Strategy::PostFilter,
                                                              Strategy::Navigate, Strategy::TwoHop),
                                            ::testing::Bool()));

TEST(Engine, FillsThePageWhenTheGraphRunsDry) {
    // Two tight, distant clusters. Asking near one for products that exist only in the other
    // strands a two-hop walk, so only the fallback can answer.
    auto config = test::small_config(kDim);
    config.costs.check_row = 1e6;  // make the planner prefer the graph on a small catalogue
    config.costs.navigate_hit = 1e6;
    SearchEngine engine(config);
    Rng rng(4);
    std::vector<Product> products;
    for (std::size_t i = 0; i < 2000; ++i) {
        const bool lamp = i % 10 == 0;
        std::vector<float> v(kDim, 0.0F);
        v[lamp ? 0 : 1] = 10.0F;
        for (float& x : v) {
            x += static_cast<float>(0.2 * rng.normal());
        }
        products.push_back({i + 1, {static_cast<std::uint16_t>(lamp ? 1 : 0), 0, 100, true}, v});
    }
    engine.bulk_load(products, 1);
    Filter lamps;
    lamps.category = 1;
    const SearchRequest request{products[1].embedding, 10, 40, lamps};
    auto forced = request;
    forced.strategy = Strategy::TwoHop;
    ASSERT_LT(engine.search(forced).hits.size(), 10U);

    const auto response = engine.search(request);
    EXPECT_EQ(response.plan.strategy, Strategy::TwoHop);
    EXPECT_TRUE(response.fell_back);
    auto exact = request;
    exact.strategy = Strategy::Exact;
    EXPECT_EQ(response.hits, engine.search(exact).hits);
}

TEST(Engine, PostFilteringLosesResults) {
    const auto engine = loaded(1500);
    Filter rare;
    rare.brands = {3};
    rare.category = 3;
    Rng rng(6);
    const auto query = test::random_vector(kDim, rng);
    const auto naive = engine.search({query, 10, 20, rare, Strategy::PostFilter});
    const auto planned = engine.search({query, 10, 20, rare});
    EXPECT_LT(naive.hits.size(), planned.hits.size());
    EXPECT_EQ(planned.hits.size(), 10U);
}

TEST(Engine, ShortPageOnlyWhenTheShopHasNoMore) {
    const auto engine = loaded(300);
    Filter filter;
    filter.max_price_pence = 400;
    const std::vector<float> query(kDim, 1.0F);
    const auto all = engine.search({query, 300, 300, filter, Strategy::Exact}).hits.size();
    ASSERT_GT(all, 0U);
    EXPECT_EQ(engine.search({query, 300, 64, filter}).hits.size(), all);
    filter.max_price_pence = 1;
    EXPECT_TRUE(engine.search({query, 5, 64, filter}).hits.empty());
}

TEST(Engine, AttributeUpdatesApplyAtOnce) {
    auto engine = loaded(200);
    const auto query = engine.embedding(17).value();
    Filter filter;
    filter.min_price_pence = 50'000;
    EXPECT_TRUE(engine.search({query, 5, 64, filter}).hits.empty());
    EXPECT_TRUE(engine.update_attributes(17, {1, 1, 60'000, true}));
    EXPECT_EQ(ids_of(engine.search({query, 5, 64, filter})), (std::set<ProductId>{17}));
    EXPECT_FALSE(engine.update_attributes(9999, {}));
}

TEST(Engine, UpsertReplacesAProductAndNeverShowsItTwice) {
    auto engine = loaded(1000);
    const auto old_place = engine.embedding(42).value();
    Rng rng(8);
    const auto new_place = test::random_vector(kDim, rng);
    engine.upsert({42, {1, 1, 500, true}, new_place});
    EXPECT_EQ(engine.stats().live, 1000U);
    EXPECT_EQ(engine.stats().tombstones, 1U);
    EXPECT_EQ(engine.search({new_place, 1, 64, {}}).hits.front().id, 42U);
    EXPECT_NE(engine.search({old_place, 1, 64, {}}).hits.front().id, 42U);

    // The same embedding again changes only the attributes, so no new node.
    engine.upsert({42, {1, 1, 900, true}, engine.embedding(42).value()});
    EXPECT_EQ(engine.find(42)->price_pence, 900);
    const auto everything = engine.search({new_place, 1000, 1000, {}, Strategy::Exact});
    EXPECT_EQ(ids_of(everything).size(), everything.hits.size());
}

TEST(Engine, RemovedProductsVanishAndCompactReusesTheirSlots) {
    auto engine = loaded(800);
    const auto query = engine.embedding(100).value();
    EXPECT_TRUE(engine.remove(100));
    EXPECT_FALSE(engine.remove(100));
    EXPECT_FALSE(engine.find(100).has_value());
    for (const auto strategy : {Strategy::Exact, Strategy::Navigate, Strategy::TwoHop}) {
        EXPECT_FALSE(ids_of(engine.search({query, 10, 64, {}, strategy})).contains(100));
    }
    const std::size_t bytes = engine.stats().vector_bytes;
    EXPECT_EQ(engine.compact(), 1U);
    EXPECT_EQ(engine.compact(), 0U);
    EXPECT_EQ(engine.stats().free_slots, 1U);
    engine.upsert({5000, {}, query});
    EXPECT_EQ(engine.stats().free_slots, 0U);
    EXPECT_EQ(engine.stats().vector_bytes, bytes);
    EXPECT_EQ(engine.search({query, 1, 64, {}}).hits.front().id, 5000U);
}

TEST(Engine, SharedPhotosAreAllFound) {
    // Forty sellers listing the same item with the supplier's photo, added one at a time.
    auto engine = loaded(500);
    Rng rng(12);
    const auto photo = test::random_vector(kDim, rng);
    for (ProductId id = 7000; id < 7040; ++id) {
        engine.upsert({id, {1, 1, 100, true}, photo});
    }
    EXPECT_EQ(engine.compact(), 0U);
    EXPECT_TRUE(engine.state().graph.unreachable().empty());
    const auto found = ids_of(engine.search({photo, 40, 64, {}, Strategy::Navigate}));
    EXPECT_EQ(found.size(), 40U);
    EXPECT_EQ(*found.begin(), 7000U);
}

class Growing : public ::testing::TestWithParam<bool> {};

TEST_P(Growing, WorksWithoutABulkLoad) {
    SearchEngine engine(test::small_config(kDim, GetParam()));
    const auto products = test::random_products(400, kDim, 31);
    for (const auto& product : products) {
        engine.upsert(product);
    }
    std::size_t found = 0;
    for (const auto& product : products) {
        const auto hits = engine.search({product.embedding, 1, 64, {}, Strategy::Navigate}).hits;
        found += !hits.empty() && hits.front().id == product.id ? 1U : 0U;
    }
    EXPECT_GT(found, 392U);
}
INSTANTIATE_TEST_SUITE_P(Quantised, Growing, ::testing::Bool());

TEST(Engine, RejectsBadInputAndStaysUsable) {
    SearchEngine engine(test::small_config(kDim));
    auto products = test::random_products(20, kDim, 1);
    products[10].id = products[3].id;
    EXPECT_THROW(engine.bulk_load(products, 1), std::invalid_argument);
    products[10].id = 11;
    products[12].embedding.assign(kDim, 0.0F);
    EXPECT_THROW(engine.bulk_load(products, 1), std::invalid_argument);
    EXPECT_EQ(engine.stats().live, 0U);
    products[12].embedding[0] = 1.0F;
    engine.bulk_load(products, 1);
    EXPECT_EQ(engine.stats().live, 20U);
    EXPECT_THROW(engine.bulk_load(products, 1), std::logic_error);

    const std::vector<float> short_query(3, 1.0F);
    const std::vector<float> query(kDim, 1.0F);
    EXPECT_THROW(static_cast<void>(engine.search({short_query, 5, 10, {}})), std::invalid_argument);
    EXPECT_THROW(static_cast<void>(engine.search({query, 0, 10, {}})), std::invalid_argument);
    EXPECT_THROW(engine.upsert({3, {0, 0, -5, true}, query}), std::invalid_argument);
    EXPECT_EQ(engine.stats().tombstones, 0U);
}

TEST(Engine, SearchesRunWhileProductsChange) {
    auto engine = loaded(600);
    std::atomic<bool> stop{false};
    std::atomic<std::size_t> wrong{0};
    std::atomic<std::size_t> searches{0};
    {
        std::vector<std::jthread> readers;
        for (std::uint64_t r = 0; r < 3; ++r) {
            readers.emplace_back([&, r] {
                Rng rng(r);
                Filter filter;
                filter.max_price_pence = 5000;
                while (!stop) {
                    const auto query = test::random_vector(kDim, rng);
                    const auto response = engine.search({query, 5, 32, filter});
                    // Products 1-100 are never touched below and always cost too much.
                    for (const Hit& hit : response.hits) {
                        wrong += hit.id <= 100 ? 1U : 0U;
                    }
                    ++searches;
                }
            });
        }
        for (ProductId id = 1; id <= 100; ++id) {
            engine.update_attributes(id, {0, 0, 9000, true});
        }
        wrong = 0;  // searches that began before the prices went up don't count
        Rng rng(50);
        for (ProductId i = 0; i < 150; ++i) {
            engine.remove(101 + i);
            engine.upsert({10'000 + i, {1, 1, 100, true}, test::random_vector(kDim, rng)});
            if (i % 50 == 49) {
                engine.compact();
            }
        }
        while (searches < 20) {
            std::this_thread::yield();
        }
        stop = true;
    }
    EXPECT_EQ(engine.stats().live, 600U);
    EXPECT_LE(wrong.load(), 15U);  // at most one page per reader that straddled the reset
}

}  // namespace
}  // namespace pvs
