#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "pvs/distance.hpp"

namespace pvs {

/// The facts a shopper can filter on.
struct Attributes {
    std::uint16_t category = 0;
    std::uint16_t brand = 0;
    std::int32_t price_pence = 0;
    bool in_stock = true;

    friend bool operator==(const Attributes&, const Attributes&) = default;
};

/// All conditions must hold. An empty filter matches everything.
struct Filter {
    std::optional<std::uint16_t> category;
    std::vector<std::uint16_t> brands;  ///< any of these; empty means any brand
    std::optional<std::int32_t> min_price_pence;
    std::optional<std::int32_t> max_price_pence;
    bool in_stock_only = false;

    [[nodiscard]] bool empty() const noexcept;
};

/// Attributes and liveness by slot, one array per column. A deleted slot matches no filter.
class AttributeTable {
  public:
    void put(NodeId slot, const Attributes& attributes);
    void kill(NodeId slot) { live_[slot] = 0; }

    [[nodiscard]] std::size_t size() const noexcept { return live_.size(); }
    [[nodiscard]] bool live(NodeId slot) const noexcept { return live_[slot] != 0; }
    [[nodiscard]] Attributes get(NodeId slot) const;

  private:
    friend class CompiledFilter;
    std::vector<std::uint16_t> category_;
    std::vector<std::uint16_t> brand_;
    std::vector<std::int32_t> price_;
    std::vector<std::uint8_t> stock_;
    std::vector<std::uint8_t> live_;
};

/// A filter prepared for fast row checks. Refers to the table, which must outlive it.
class CompiledFilter {
  public:
    CompiledFilter(const AttributeTable& table, const Filter& filter);

    [[nodiscard]] bool operator()(NodeId slot) const noexcept {
        return table_->live_[slot] != 0 &&
               (category_ < 0 || table_->category_[slot] == category_) &&
               table_->price_[slot] >= min_price_ && table_->price_[slot] <= max_price_ &&
               (!in_stock_only_ || table_->stock_[slot] != 0) &&
               brand_allowed(table_->brand_[slot]);
    }

    /// Fraction of slots that match, estimated from an evenly spread sample of rows.
    [[nodiscard]] double estimate_selectivity(std::size_t sample_size = 2048) const noexcept;

    /// Every matching slot, in slot order.
    [[nodiscard]] std::vector<NodeId> matches() const;

  private:
    [[nodiscard]] bool brand_allowed(std::uint16_t brand) const noexcept {
        return brand_bits_.empty() || (brand / 64U < brand_bits_.size() &&
                                       ((brand_bits_[brand / 64U] >> (brand % 64U)) & 1U) != 0);
    }

    const AttributeTable* table_;
    int category_ = -1;
    std::int32_t min_price_;
    std::int32_t max_price_;
    bool in_stock_only_;
    std::vector<std::uint64_t> brand_bits_;
};

}  // namespace pvs
