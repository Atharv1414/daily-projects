#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "cat/exposure.hpp"
#include "cat/hazard.hpp"

namespace cat {

/// A town in the invented region: where it is and how flood-defended it is.
struct Town {
    std::string name;
    std::uint32_t x = 0;
    std::uint32_t y = 0;
    double radius_cells = 0.0;
    double weight = 0.0;      ///< share of the book written there
    double defence_rp = 0.0;  ///< standard of the river/sea defences, 0 = none
    double value_factor = 1.0;
};

struct RegionConfig {
    std::uint32_t width = 160;   ///< cells of 500 m: 80 km
    std::uint32_t height = 110;  ///< 55 km
    std::uint32_t locations = 60'000;
    std::uint32_t river_events_per_reach = 150;
    std::uint32_t surface_events_per_town = 60;
    std::uint32_t coastal_events_per_segment = 80;
    std::uint64_t seed = 2027;
};

/// Everything the engine needs, generated deterministically from one seed.
struct Region {
    Grid grid;
    std::vector<Town> towns;
    Portfolio portfolio;
    EventCatalogue catalogue;
};

/// Builds "Wexmoor Vale": three rivers draining east to a coast, nine towns, a home and
/// small-business flood book, and a stochastic catalogue of river, surface-water and
/// coastal events whose rates honour each source's return periods.
[[nodiscard]] Region generate_region(const RegionConfig& config);

/// Only the hazard part, for using a portfolio read from CSV.
[[nodiscard]] Region generate_hazard(const RegionConfig& config);

}  // namespace cat
