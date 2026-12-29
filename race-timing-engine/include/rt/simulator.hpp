#pragma once

#include <cstdint>
#include <unordered_map>
#include <vector>

#include "rt/clock.hpp"
#include "rt/model.hpp"
#include "rt/snapshot.hpp"

namespace rt {

/// How messy the simulated race day is. The defaults are a bad but believable day.
struct RaceSettings {
    std::uint64_t seed = 20261229;
    std::uint32_t entrants = 12000;
    std::uint32_t relay_teams = 150;
    /// Entered, never turned up.
    double did_not_start = 0.04;
    /// Started, stopped on the course.
    double did_not_finish = 0.015;
    /// A mat fails to see a chip at all.
    double mat_miss = 0.012;
    /// One mat's clock jumps mid-race, which no straight line can correct.
    bool one_mat_clock_jumps = true;
    /// Chips that answer at a mat they never crossed, from a car boot or a spectator's pocket.
    double stray_reads = 0.002;
    /// Runners who leave the course and rejoin past a mat.
    std::uint32_t course_cutters = 6;
    /// Relay legs that set off before their team-mate arrived.
    double early_handovers = 0.05;
    /// Two runners wearing chips registered to the same tag.
    std::uint32_t cloned_tags = 3;
    /// Reads are delivered in batches that are shuffled: mats buffer when signal drops.
    Millis delivery_jitter = 45 * kMillisPerSecond;
};

/// What really happened, for checking the engine against.
struct RaceTruth {
    /// True crossing time per tag and mat, before any mat missed anything.
    std::unordered_map<std::uint64_t, Millis> crossings;
    std::vector<TagId> non_starters;
    std::vector<TagId> non_finishers;
    std::vector<TagId> course_cutters;
    std::vector<TagId> cloned_tags;
    /// Mats whose clock jumped.
    std::vector<MatId> broken_clocks;
    /// True finish time (chip) per finishing tag.
    std::unordered_map<TagId, Millis> chip_times;
};

struct SimulatedRace {
    RaceArchive archive;
    RaceTruth truth;
};

[[nodiscard]] std::uint64_t truth_key(TagId tag, MatId mat);

/// Builds the Marshgate Half Marathon course: start, four splits and the finish.
[[nodiscard]] Course marshgate_course();

/// Generates a whole race day: entrants, pacing, mat reads with their clock errors and the
/// delivery order the engine will really see.
[[nodiscard]] SimulatedRace simulate_race(const Course& course, const RaceSettings& settings);

}  // namespace rt
