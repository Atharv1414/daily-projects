#pragma once

#include <string>
#include <tuple>

#include "hyd/network.hpp"

namespace hyd::test {

/// Reservoir at 50 m feeding one junction at ground level 0 through a 1 km, 200 mm main.
inline Network one_pipe(double demand = 0.02) {
    Network net;
    const auto source = net.add_node({.id = "R", .type = NodeType::Reservoir, .elevation = 50.0});
    const auto tap = net.add_node({.id = "J", .base_demand = demand, .customers = 10});
    std::ignore = net.add_link({.id = "P",
                                .from = source,
                                .to = tap,
                                .length = 1000.0,
                                .diameter = 0.2,
                                .roughness = 100.0});
    return net;
}

inline std::size_t add_pipe(Network& net, const std::string& id, std::size_t from, std::size_t to,
                            double length = 100.0, double diameter = 0.15) {
    return net.add_link({.id = id, .from = from, .to = to, .length = length, .diameter = diameter});
}

}  // namespace hyd::test
