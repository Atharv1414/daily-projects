#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "pvs/engine.hpp"
#include "pvs/rng.hpp"

namespace pvs {

struct CatalogueOptions {
    std::size_t products = 100'000;
    std::size_t dim = 96;
    std::uint64_t seed = 2026;
};

/// Larkspur & Finch: an invented homeware marketplace. Embeddings stand in for an image model's:
/// each category has its own region, styles form clusters shared across categories, and products
/// vary smoothly within them.
class Catalogue {
  public:
    explicit Catalogue(CatalogueOptions options);

    [[nodiscard]] const std::vector<Product>& products() const noexcept { return products_; }
    [[nodiscard]] const CatalogueOptions& options() const noexcept { return options_; }

    /// A product that isn't in the catalogue, drawn the same way. `id` also selects the draw.
    [[nodiscard]] Product make_product(ProductId id) const;

    /// What the image model might return for a shopper's phone photo of `product`: poor light and a
    /// cluttered room move it away from the studio shot, partly in one direction for all photos.
    [[nodiscard]] std::vector<float> photo_of(const Product& product, Rng& rng) const;

    [[nodiscard]] static std::uint16_t category_count() noexcept;
    [[nodiscard]] static std::uint16_t brand_count() noexcept;
    [[nodiscard]] static std::string category_name(std::uint16_t category);
    [[nodiscard]] static std::string brand_name(std::uint16_t brand);
    /// Returns -1 if there is no such category.
    [[nodiscard]] static int find_category(const std::string& name) noexcept;

  private:
    CatalogueOptions options_;
    std::vector<std::vector<float>> category_centres_;
    std::vector<std::vector<float>> style_centres_;
    std::vector<std::vector<float>> variation_;  ///< directions products vary in, per category
    std::vector<float> photo_shift_;
    std::vector<Product> products_;
};

}  // namespace pvs
