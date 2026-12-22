#include "pvs/catalogue.hpp"

#include <gtest/gtest.h>

#include <set>
#include <stdexcept>

namespace pvs {
namespace {

TEST(Catalogue, IsReproducibleAndSeedDependent) {
    const Catalogue a({200, 32, 1});
    const Catalogue b({200, 32, 1});
    const Catalogue c({200, 32, 2});
    EXPECT_EQ(a.products()[150].embedding, b.products()[150].embedding);
    EXPECT_EQ(a.products()[150].attributes, b.products()[150].attributes);
    EXPECT_NE(a.products()[150].embedding, c.products()[150].embedding);
}

TEST(Catalogue, SizeDoesNotChangeExistingProducts) {
    const Catalogue small({50, 32, 1});
    const Catalogue large({500, 32, 1});
    EXPECT_EQ(small.products()[49].embedding, large.products()[49].embedding);
}

TEST(Catalogue, ProductsAreValidAndCoverEveryCategory) {
    const Catalogue catalogue({5000, 32, 1});
    std::set<std::uint16_t> categories;
    for (const auto& product : catalogue.products()) {
        ASSERT_LT(product.attributes.category, Catalogue::category_count());
        ASSERT_LT(product.attributes.brand, Catalogue::brand_count());
        ASSERT_GT(product.attributes.price_pence, 0);
        categories.insert(product.attributes.category);
    }
    EXPECT_EQ(categories.size(), Catalogue::category_count());
}

TEST(Catalogue, PhotosMoveAwayFromTheStudioShotButStayClose) {
    const Catalogue catalogue({100, 64, 1});
    Rng rng(5);
    const auto& product = catalogue.products()[10];
    const auto photo = catalogue.photo_of(product, rng);
    const float moved = squared_l2(photo.data(), product.embedding.data(), 64);
    EXPECT_GT(moved, 0.01F);
    EXPECT_LT(moved, 0.5F);
}

TEST(Catalogue, NamesAndLookups) {
    EXPECT_EQ(Catalogue::find_category("rugs"), 1);
    EXPECT_EQ(Catalogue::find_category("spaceships"), -1);
    std::set<std::string> brands;
    for (std::uint16_t brand = 0; brand < Catalogue::brand_count(); ++brand) {
        brands.insert(Catalogue::brand_name(brand));
    }
    EXPECT_EQ(brands.size(), Catalogue::brand_count());
    EXPECT_THROW(Catalogue({10, 4, 1}), std::invalid_argument);
}

}  // namespace
}  // namespace pvs
