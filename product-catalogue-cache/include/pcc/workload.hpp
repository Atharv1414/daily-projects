#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>
#include <vector>

#include "pcc/types.hpp"

namespace pcc {

/// Shapes of product-page traffic on an online shop's catalogue service.
enum class Workload {
    Steady,     ///< Zipf popularity over the whole catalogue: a normal trading day.
    FlashSale,  ///< Steady traffic plus a hot set of sale items that changes every phase.
    Crawler,    ///< Steady traffic interleaved with a bot walking every product id in order.
    Browsing,   ///< Shoppers re-opening products they viewed moments ago (strong recency).
};

[[nodiscard]] std::string_view to_string(Workload workload) noexcept;
[[nodiscard]] std::optional<Workload> parse_workload(std::string_view text) noexcept;
[[nodiscard]] std::vector<Workload> all_workloads();

struct TraceSpec {
    Workload workload{Workload::Steady};
    std::size_t products{100'000};
    std::size_t requests{1'000'000};
    double zipf_exponent{0.9};
    std::uint64_t seed{42};
    // FlashSale
    std::size_t flash_phases{8};
    std::size_t flash_items{500};
    double flash_share{0.3};
    // Crawler
    double crawler_share{0.3};
    // Browsing
    double revisit_share{0.5};
    std::size_t revisit_depth{40};
};

/// Generates a deterministic sequence of product keys. Product ids are scattered through
/// `mix64` so that popularity is not correlated with key order.
[[nodiscard]] std::vector<Key> generate_trace(const TraceSpec& spec);

[[nodiscard]] Key product_key(std::uint64_t product_id) noexcept;

}  // namespace pcc
