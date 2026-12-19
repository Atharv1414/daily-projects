#pragma once

#include <string>
#include <vector>

#include "tlp/model.hpp"

namespace tlp::test {

inline Item make_item(std::string id, Dims dims, double kg, double top_load, int drop = 1,
                      bool upright = true, bool fragile = false) {
    Item it;
    it.id = std::move(id);
    it.sku = "TEST";
    it.dims = dims;
    it.weight_kg = kg;
    it.max_top_load_kg = top_load;
    it.drop = drop;
    it.upright = upright;
    it.fragile = fragile;
    return it;
}

inline std::vector<Item> uk_pallets(int n, Mm height, double kg, double top_load, int drop = 1) {
    std::vector<Item> items;
    for (int i = 0; i < n; ++i) {
        items.push_back(
            make_item("P" + std::to_string(i), {1200, 1000, height}, kg, top_load, drop));
    }
    return items;
}

}  // namespace tlp::test
