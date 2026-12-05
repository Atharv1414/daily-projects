#pragma once

#include <cstdint>

#include "rjp/network.hpp"

namespace rjp {

struct GeneratorConfig {
    std::uint64_t seed = 42;
    double density = 1.0;     ///< Multiplies service frequency (2.0 = twice as many trains).
    int jitter_minutes = 1;   ///< Random +/- whole-minute variation on each run time.
    bool peak_extras = true;  ///< Extra stopping services in the morning and evening peaks.
    Time first_departure = hms(5, 45);
    Time last_departure = hms(22, 30);
};

/// Builds a synthetic weekday timetable for a simplified Great Britain intercity network:
/// 70+ stations on the East Coast, West Coast, Midland and Great Western main lines,
/// CrossCountry, TransPennine, Northern and ScotRail links, with fast and stopping
/// patterns in both directions, realistic minimum connection times at large stations,
/// and the London and Glasgow cross-city transfers as footpaths. Deterministic per seed.
[[nodiscard]] Network generate_network(const GeneratorConfig& config = {});

}  // namespace rjp
