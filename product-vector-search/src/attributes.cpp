#include "pvs/attributes.hpp"

#include <algorithm>
#include <limits>
#include <stdexcept>

namespace pvs {

bool Filter::empty() const noexcept {
    return !category && brands.empty() && !min_price_pence && !max_price_pence && !in_stock_only;
}

void AttributeTable::put(NodeId slot, const Attributes& attributes) {
    if (attributes.price_pence < 0) {
        throw std::invalid_argument("price cannot be negative");
    }
    if (slot > size()) {
        throw std::invalid_argument("slots must be filled in order");
    }
    if (slot == size()) {
        category_.push_back(0);
        brand_.push_back(0);
        price_.push_back(0);
        stock_.push_back(0);
        live_.push_back(0);
    }
    category_[slot] = attributes.category;
    brand_[slot] = attributes.brand;
    price_[slot] = attributes.price_pence;
    stock_[slot] = attributes.in_stock ? 1 : 0;
    live_[slot] = 1;
}

Attributes AttributeTable::get(NodeId slot) const {
    return {category_.at(slot), brand_.at(slot), price_.at(slot), stock_.at(slot) != 0};
}

CompiledFilter::CompiledFilter(const AttributeTable& table, const Filter& filter)
    : table_(&table),
      min_price_(filter.min_price_pence.value_or(0)),
      max_price_(filter.max_price_pence.value_or(std::numeric_limits<std::int32_t>::max())),
      in_stock_only_(filter.in_stock_only) {
    if (min_price_ > max_price_) {
        throw std::invalid_argument("minimum price is above maximum price");
    }
    if (filter.category) {
        category_ = *filter.category;
    }
    for (const std::uint16_t brand : filter.brands) {
        const std::size_t word = brand / 64U;
        if (word >= brand_bits_.size()) {
            brand_bits_.resize(word + 1, 0);
        }
        brand_bits_[word] |= std::uint64_t{1} << (brand % 64U);
    }
}

double CompiledFilter::estimate_selectivity(std::size_t sample_size) const noexcept {
    const std::size_t rows = table_->size();
    if (rows == 0 || sample_size == 0) {
        return 0.0;
    }
    const std::size_t samples = std::min(sample_size, rows);
    std::size_t hits = 0;
    for (std::size_t i = 0; i < samples; ++i) {
        // samples <= 2^32 and rows < 2^32, so the product fits in 64 bits.
        hits += (*this)(static_cast<NodeId>(i * rows / samples)) ? 1U : 0U;
    }
    return static_cast<double>(hits) / static_cast<double>(samples);
}

std::vector<NodeId> CompiledFilter::matches() const {
    std::vector<NodeId> out;
    for (NodeId slot = 0; slot < table_->size(); ++slot) {
        if ((*this)(slot)) {
            out.push_back(slot);
        }
    }
    return out;
}

}  // namespace pvs
