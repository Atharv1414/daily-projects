#pragma once

#include <cstddef>
#include <cstdint>

#include "hyd/network.hpp"

namespace hyd {

struct TownOptions {
    std::size_t columns = 16;  ///< street junctions across each district
    std::size_t rows = 14;
    std::uint64_t seed = 1903;
    double valve_probability = 0.55;  ///< chance of an isolation valve at each pipe end
};

/// The invented town of Thornby: six metered districts on a looped trunk main. Five are fed by
/// gravity through pressure-reducing valves. The sixth, High Moor, is above the treatment works
/// and is pumped to a service reservoir. Pipes are sized from the demand they carry.
[[nodiscard]] Network make_town(const TownOptions& options = {});

/// A plain looped grid with one source at a corner, for benchmarks and scaling tests.
[[nodiscard]] Network make_grid(std::size_t columns, std::size_t rows, std::uint64_t seed = 7);

}  // namespace hyd
