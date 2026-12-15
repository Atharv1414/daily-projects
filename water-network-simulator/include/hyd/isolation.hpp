#pragma once

#include <cstddef>
#include <vector>

#include "hyd/network.hpp"
#include "hyd/solver.hpp"

namespace hyd {

/// The smallest part of the network that can be shut off: everything between a set of valves.
struct Segment {
    std::vector<std::size_t> links;
    std::vector<std::size_t> nodes;
    std::vector<std::size_t> valves;  ///< indices into Network::valves that must be closed
    int customers = 0;
    double pipe_length = 0.0;
};

struct IsolationPlan {
    std::vector<Segment> segments;
    std::vector<std::size_t> segment_of_link;
    std::vector<std::size_t> segment_of_node;
};

/// Pumps, PRVs, reservoirs and tanks are taken to have working valves of their own.
[[nodiscard]] IsolationPlan find_segments(const Network& network);

/// Applies a shut-off to a set of conditions: the section's nodes go out of service and every pipe
/// touching it is closed.
void shut_segment(const Network& network, const Segment& segment, Conditions& conditions);

struct OutageImpact {
    std::size_t segment = kNone;
    int in_segment = 0;     ///< properties inside the shut section
    int cut_off = 0;        ///< properties beyond it with no other route to a source
    int low_pressure = 0;   ///< still connected, but pushed below the reference level
    double unserved = 0.0;  ///< m3/s of demand not met, including the three groups above
    bool converged = true;

    [[nodiscard]] int affected() const { return in_segment + cut_off + low_pressure; }
};

/// Solves the network once per segment at `demand_factor` times average demand. Most affected
/// first.
[[nodiscard]] std::vector<OutageImpact> rank_outages(const HydraulicSolver& solver,
                                                     const IsolationPlan& plan,
                                                     double demand_factor, std::size_t threads);

struct SeizedValve {
    std::size_t valve = kNone;
    int planned_customers = 0;  ///< properties in the smaller section the valve protects
    int extra_customers = 0;    ///< in the larger one, which must go off too if it is seized
};

/// Which valves matter most to keep in working order.
[[nodiscard]] std::vector<SeizedValve> rank_seized_valves(const Network& network,
                                                          const IsolationPlan& plan);

}  // namespace hyd
