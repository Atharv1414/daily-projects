#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

#include "pcc/policy.hpp"
#include "pcc/types.hpp"

namespace pcc {

struct SimulationResult {
    std::string policy;
    std::size_t capacity{0};
    std::uint64_t requests{0};
    std::uint64_t hits{0};
    std::uint64_t evictions{0};
    double nanos_per_request{0.0};

    [[nodiscard]] double hit_ratio() const noexcept {
        return requests == 0 ? 0.0 : static_cast<double>(hits) / static_cast<double>(requests);
    }
};

/// Replays a trace through a policy as a read-through cache would: hit, or miss then insert.
[[nodiscard]] SimulationResult simulate(EvictionPolicy& policy, std::span<const Key> trace);

/// Belady's clairvoyant MIN algorithm: evicts the key whose next use is furthest away. No online
/// policy can beat it, so it is the ceiling every real policy is measured against.
[[nodiscard]] SimulationResult simulate_optimal(std::span<const Key> trace, std::size_t capacity);

/// Runs every policy plus the optimum on the same trace.
[[nodiscard]] std::vector<SimulationResult> compare_policies(std::span<const Key> trace,
                                                             std::size_t capacity);

}  // namespace pcc
