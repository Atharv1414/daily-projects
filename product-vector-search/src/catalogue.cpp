#include "pvs/catalogue.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <string_view>

namespace pvs {

namespace {

struct CategorySpec {
    std::string_view name;
    double weight;         ///< share of the catalogue
    double typical_price;  ///< median, in pounds
};

constexpr std::array<CategorySpec, 14> kCategories{{{"cushions", 0.16, 22},
                                                    {"rugs", 0.12, 130},
                                                    {"table-lamps", 0.10, 55},
                                                    {"wall-art", 0.14, 38},
                                                    {"vases", 0.09, 28},
                                                    {"throws", 0.07, 45},
                                                    {"mirrors", 0.06, 85},
                                                    {"armchairs", 0.05, 420},
                                                    {"side-tables", 0.05, 110},
                                                    {"bedding", 0.07, 65},
                                                    {"candles", 0.05, 16},
                                                    {"sofas", 0.02, 950},
                                                    {"clocks", 0.015, 40},
                                                    {"bar-stools", 0.005, 95}}};
constexpr std::uint16_t kBrands = 120;
constexpr std::size_t kStyles = 30;
constexpr std::size_t kVariation = 14;

std::vector<float> random_unit(std::size_t dim, Rng& rng) {
    std::vector<float> v(dim);
    do {
        for (float& x : v) {
            x = static_cast<float>(rng.normal());
        }
    } while (!normalise(v));
    return v;
}

void add_scaled(std::vector<float>& into, const std::vector<float>& from, double scale) {
    for (std::size_t i = 0; i < into.size(); ++i) {
        into[i] += static_cast<float>(scale) * from[i];
    }
}

}  // namespace

Catalogue::Catalogue(CatalogueOptions options) : options_(options) {
    if (options.dim < 8) {
        throw std::invalid_argument("catalogue embeddings need at least 8 dimensions");
    }
    Rng rng(options.seed);
    for (std::size_t i = 0; i < kCategories.size(); ++i) {
        category_centres_.push_back(random_unit(options.dim, rng));
    }
    for (std::size_t i = 0; i < kStyles; ++i) {
        style_centres_.push_back(random_unit(options.dim, rng));
    }
    for (std::size_t i = 0; i < kCategories.size() * kVariation; ++i) {
        variation_.push_back(random_unit(options.dim, rng));
    }
    photo_shift_ = random_unit(options.dim, rng);
    products_.reserve(options.products);
    for (std::size_t i = 0; i < options.products; ++i) {
        products_.push_back(make_product(i + 1));
    }
}

Product Catalogue::make_product(ProductId id) const {
    Rng rng(mix64(options_.seed) ^ mix64(id));
    double pick = rng.uniform();
    std::size_t category = 0;
    while (category + 1 < kCategories.size() && pick >= kCategories[category].weight) {
        pick -= kCategories[category].weight;
        ++category;
    }
    Product product;
    product.id = id;
    product.attributes.category = static_cast<std::uint16_t>(category);
    // Squaring the draw gives a few big brands and a long tail.
    const double u = rng.uniform();
    product.attributes.brand = static_cast<std::uint16_t>(u * u * kBrands);
    const double pounds = kCategories[category].typical_price * std::exp(0.55 * rng.normal());
    product.attributes.price_pence = static_cast<std::int32_t>(std::lround(pounds * 100.0));
    product.attributes.in_stock = rng.uniform() < 0.82;

    const std::size_t style = (product.attributes.brand * 7U + rng.below(6)) % kStyles;
    product.embedding = category_centres_[category];
    add_scaled(product.embedding, style_centres_[style], 0.55);
    for (std::size_t i = 0; i < kVariation; ++i) {
        const double spread = 0.34 / std::sqrt(1.0 + 0.35 * static_cast<double>(i));
        add_scaled(product.embedding, variation_[category * kVariation + i], spread * rng.normal());
    }
    const double noise = 0.25 / std::sqrt(static_cast<double>(options_.dim));
    for (float& x : product.embedding) {
        x += static_cast<float>(noise * rng.normal());
    }
    if (!normalise(product.embedding)) {
        throw std::logic_error("generated a zero embedding");
    }
    return product;
}

std::vector<float> Catalogue::photo_of(const Product& product, Rng& rng) const {
    std::vector<float> photo = product.embedding;
    add_scaled(photo, photo_shift_, 0.25);
    add_scaled(photo, random_unit(options_.dim, rng), 0.35);
    if (!normalise(photo)) {
        throw std::logic_error("generated a zero embedding");
    }
    return photo;
}

std::uint16_t Catalogue::category_count() noexcept {
    return static_cast<std::uint16_t>(kCategories.size());
}

std::uint16_t Catalogue::brand_count() noexcept { return kBrands; }

std::string Catalogue::category_name(std::uint16_t category) {
    return std::string(kCategories.at(category).name);
}

std::string Catalogue::brand_name(std::uint16_t brand) {
    static constexpr std::array<std::string_view, 12> kFirst{"Alder", "Bracken", "Copse", "Dunlin",
                                                             "Ember", "Fallow",  "Gorse", "Heron",
                                                             "Inlet", "Juniper", "Kiln",  "Linnet"};
    static constexpr std::array<std::string_view, 10> kLast{
        "& Co", "Studio", "Home", "Works", "Loom", "House", "Makers", "Lane", "Trading", "Goods"};
    return std::string(kFirst.at(brand % 12U)) + " " + std::string(kLast.at(brand / 12U % 10U));
}

int Catalogue::find_category(const std::string& name) noexcept {
    const auto found = std::find_if(kCategories.begin(), kCategories.end(),
                                    [&](const CategorySpec& spec) { return spec.name == name; });
    return found == kCategories.end() ? -1 : static_cast<int>(found - kCategories.begin());
}

}  // namespace pvs
