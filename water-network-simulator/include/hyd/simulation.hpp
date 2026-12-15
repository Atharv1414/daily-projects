#pragma once

#include <optional>
#include <vector>

#include "hyd/network.hpp"
#include "hyd/solver.hpp"

namespace hyd {

struct Burst {
    std::size_t node = kNone;
    double coefficient = 0.0;  ///< m3/s per m^0.5, see orifice_coefficient()
    double starts = 0.0;       ///< seconds
    double repaired = 1e18;
};

/// Sharp-edged orifice: flow = 0.6 * area * sqrt(2 g pressure).
[[nodiscard]] double orifice_coefficient(double hole_diameter);

struct TimeStep {
    double time = 0.0;
    double duration = 0.0;           ///< how long these flows last
    std::vector<double> tank_level;  ///< by node, at the start of the step
    std::vector<char> link_running;  ///< by link: not closed by status or control
    HydraulicState state;
};

struct DayTotals {
    double requested = 0.0;  ///< m3
    double delivered = 0.0;
    double leaked = 0.0;
    double from_reservoirs = 0.0;
    double tank_change = 0.0;
    double pump_energy_kwh = 0.0;
    int unconverged_steps = 0;
    /// Property-hours with pressure below the DG2 reference level.
    double low_pressure_property_hours = 0.0;
};

/// The UK reference level for pressure at a property (Ofwat's DG2 register), in metres.
inline constexpr double kReferencePressure = 10.0;

struct DayResult {
    std::vector<TimeStep> steps;
    DayTotals totals;
};

/// Runs the clock: solve, find the next event (pattern change, tank full or empty, control level
/// reached, burst start or repair), move the tanks to it, repeat.
[[nodiscard]] DayResult simulate_day(HydraulicSolver& solver,
                                     const std::optional<Burst>& burst = std::nullopt,
                                     double pump_efficiency = 0.72);

}  // namespace hyd
