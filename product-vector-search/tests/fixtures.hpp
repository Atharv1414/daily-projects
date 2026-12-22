#pragma once

#include <vector>

#include "pvs/engine.hpp"
#include "pvs/rng.hpp"

namespace pvs::test {

inline std::vector<float> random_vector(std::size_t dim, Rng& rng) {
    std::vector<float> v(dim);
    for (float& x : v) {
        x = static_cast<float>(rng.normal());
    }
    return v;
}

inline VectorSet random_set(std::size_t rows, std::size_t dim, std::uint64_t seed) {
    Rng rng(seed);
    VectorSet out(dim);
    for (std::size_t i = 0; i < rows; ++i) {
        auto v = random_vector(dim, rng);
        static_cast<void>(normalise(v));
        out.push_back(v);
    }
    return out;
}

/// Products with ids 1..n, four categories, ten brands and prices from 100p upwards.
inline std::vector<Product> random_products(std::size_t count, std::size_t dim,
                                            std::uint64_t seed) {
    Rng rng(seed);
    std::vector<Product> out;
    for (std::size_t i = 0; i < count; ++i) {
        Attributes row{static_cast<std::uint16_t>(i % 4), static_cast<std::uint16_t>(i % 10),
                       static_cast<std::int32_t>(100 + rng.below(9900)), rng.uniform() < 0.8};
        out.push_back({i + 1, row, random_vector(dim, rng)});
    }
    return out;
}

inline EngineConfig small_config(std::size_t dim, bool quantised = false) {
    EngineConfig config;
    config.dim = dim;
    config.graph = {8, 60, 3};
    config.quantised = quantised;
    return config;
}

}  // namespace pvs::test
