#include "rt/simulator.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <vector>

#include "rt/integrity.hpp"
#include "rt/pipeline.hpp"
#include "rt/results.hpp"

namespace rt {
namespace {

RaceSettings small_settings() {
    RaceSettings settings;
    settings.entrants = 400;
    settings.relay_teams = 6;
    settings.course_cutters = 3;
    settings.cloned_tags = 2;
    return settings;
}

/// Runs the whole engine over a simulated race: fit clocks, ingest, build results.
struct Outcome {
    SimulatedRace race;
    std::vector<MatId> untrusted;
    std::vector<Result> results;
    std::unordered_map<TagId, std::vector<Split>> crossings;
};

Outcome run(const RaceSettings& settings) {
    Outcome outcome;
    const Course course = marshgate_course();
    outcome.race = simulate_race(course, settings);

    std::unordered_map<MatId, ClockModel> clocks;
    for (const auto& [mat, samples] : outcome.race.archive.syncs) {
        clocks.emplace(mat, ClockModel::fit(samples));
    }
    IngestPipeline pipeline(outcome.race.archive.course, clocks, outcome.race.archive.entrants, 2,
                            2048);
    pipeline.submit(outcome.race.archive.reads);
    outcome.crossings = pipeline.finish();
    outcome.untrusted = pipeline.untrusted_mats();

    ResultBuilder builder(outcome.race.archive.course, outcome.race.archive.entrants);
    for (const MatId mat : outcome.untrusted) {
        builder.set_clock_untrusted(mat);
    }
    outcome.results = builder.build(outcome.crossings);
    return outcome;
}

TEST(Simulator, TheSameSeedGivesTheSameRace) {
    const SimulatedRace first = simulate_race(marshgate_course(), small_settings());
    const SimulatedRace second = simulate_race(marshgate_course(), small_settings());
    ASSERT_EQ(first.archive.reads.size(), second.archive.reads.size());
    for (std::size_t index = 0; index < first.archive.reads.size(); index += 97) {
        EXPECT_EQ(first.archive.reads[index].tag, second.archive.reads[index].tag);
        EXPECT_EQ(first.archive.reads[index].device_time, second.archive.reads[index].device_time);
    }
    EXPECT_EQ(first.truth.course_cutters, second.truth.course_cutters);
}

TEST(Simulator, ADifferentSeedGivesADifferentRace) {
    RaceSettings other = small_settings();
    other.seed += 1;
    const SimulatedRace first = simulate_race(marshgate_course(), small_settings());
    const SimulatedRace second = simulate_race(marshgate_course(), other);
    EXPECT_NE(first.archive.reads.size(), second.archive.reads.size());
}

TEST(Simulator, PlantsTheProblemsItWasAskedFor) {
    const SimulatedRace race = simulate_race(marshgate_course(), small_settings());
    EXPECT_FALSE(race.truth.non_starters.empty());
    EXPECT_FALSE(race.truth.non_finishers.empty());
    EXPECT_EQ(race.truth.broken_clocks.size(), 1U);
    EXPECT_LE(race.truth.course_cutters.size(), 3U);
    EXPECT_LE(race.truth.cloned_tags.size(), 2U);
}

TEST(Simulator, DeliversReadsRoughlyButNotExactlyInOrder) {
    const SimulatedRace race = simulate_race(marshgate_course(), small_settings());
    std::size_t out_of_order = 0;
    for (std::size_t index = 1; index < race.archive.reads.size(); ++index) {
        if (race.archive.reads[index].device_time < race.archive.reads[index - 1].device_time) {
            ++out_of_order;
        }
    }
    EXPECT_GT(out_of_order, 0U) << "a tidy stream would not test the collector";
}

TEST(Simulator, EveryRelayLegIsEntered) {
    RaceSettings settings = small_settings();
    const SimulatedRace race = simulate_race(marshgate_course(), settings);
    const auto legs = static_cast<std::size_t>(
        std::count_if(race.archive.entrants.begin(), race.archive.entrants.end(),
                      [](const Entrant& entrant) { return entrant.division == Division::Relay; }));
    EXPECT_EQ(legs, settings.relay_teams * (marshgate_course().mats.size() - 1));
}

TEST(Engine, RecoversChipTimesToWithinATenthOfASecond) {
    const Outcome outcome = run(small_settings());
    std::size_t checked = 0;
    std::vector<double> errors;
    for (const Result& result : outcome.results) {
        if (result.provisional || result.status != ResultStatus::Finished) {
            continue;
        }
        const auto truth = outcome.race.truth.chip_times.find(result.tag);
        if (truth == outcome.race.truth.chip_times.end() || result.chip_time == 0) {
            continue;
        }
        errors.push_back(std::abs(static_cast<double>(result.chip_time - truth->second)));
        ++checked;
    }
    ASSERT_GT(checked, 300U);
    std::sort(errors.begin(), errors.end());
    EXPECT_LT(errors[errors.size() * 99 / 100], 100.0)
        << "99th percentile of the chip time error, in milliseconds";
}

TEST(Engine, MostOfTheFieldFinishesWithNothingToAnswer) {
    const Outcome outcome = run(small_settings());
    const ResultTotals totals = summarise(outcome.results);
    EXPECT_GT(totals.finished, 330U);
    EXPECT_GT(totals.did_not_start, 5U);
    EXPECT_GT(totals.did_not_finish, 0U);
    // Everyone is accounted for: nobody is left without an outcome.
    EXPECT_EQ(totals.finished + totals.under_review + totals.did_not_finish + totals.did_not_start,
              outcome.results.size());
}

TEST(Engine, CatchesThePlantedCourseCuttersAndClones) {
    const Outcome outcome = run(small_settings());
    const auto flagged = [&](TagId tag, ReviewFlag flag) {
        const auto result =
            std::find_if(outcome.results.begin(), outcome.results.end(),
                         [tag](const Result& candidate) { return candidate.tag == tag; });
        return result != outcome.results.end() && result->has_flag(flag);
    };
    std::size_t cutters_caught = 0;
    for (const TagId tag : outcome.race.truth.course_cutters) {
        if (flagged(tag, ReviewFlag::MissedMandatoryMat) ||
            flagged(tag, ReviewFlag::ImpossiblePace) ||
            flagged(tag, ReviewFlag::PaceOutOfKeeping)) {
            ++cutters_caught;
        }
    }
    ASSERT_FALSE(outcome.race.truth.course_cutters.empty());
    EXPECT_GE(cutters_caught * 2, outcome.race.truth.course_cutters.size())
        << "most course cutters should be caught";

    std::size_t clones_caught = 0;
    for (const TagId tag : outcome.race.truth.cloned_tags) {
        if (flagged(tag, ReviewFlag::ClonedTag)) {
            ++clones_caught;
        }
    }
    EXPECT_GT(clones_caught, 0U) << "no cloned chip was spotted";
}

TEST(Engine, FitsTheSteppedClockInPiecesRatherThanThrowingTheMatAway) {
    const Outcome outcome = run(small_settings());
    ASSERT_EQ(outcome.race.truth.broken_clocks.size(), 1U);
    const Course course = marshgate_course();
    std::unordered_map<MatId, ClockModel> clocks;
    for (const auto& [mat, samples] : outcome.race.archive.syncs) {
        clocks.emplace(mat, ClockModel::fit(samples));
    }
    const ClockModel& stepped = clocks.at(outcome.race.truth.broken_clocks[0]);
    EXPECT_GT(stepped.segments().size(), 1U);
    EXPECT_TRUE(stepped.trustworthy());
    EXPECT_EQ(stepped.breakpoints().size(), stepped.segments().size() - 1);
    EXPECT_TRUE(outcome.untrusted.empty()) << "no mat should have been refused";
    EXPECT_EQ(course.mats.size(), clocks.size());
}

TEST(Engine, LeavesTheClocksThatMerelyDriftedInOnePiece) {
    const Outcome outcome = run(small_settings());
    for (const auto& [mat, samples] : outcome.race.archive.syncs) {
        if (mat == outcome.race.truth.broken_clocks.front()) {
            continue;
        }
        const ClockModel model = ClockModel::fit(samples);
        EXPECT_EQ(model.segments().size(), 1U) << "mat " << mat << " was split without cause";
        EXPECT_TRUE(model.trustworthy());
    }
}

TEST(Engine, EstimatedSplitsLandCloseToTheRealCrossing) {
    const Outcome outcome = run(small_settings());
    std::size_t counted = 0;
    double total = 0.0;
    for (const Result& result : outcome.results) {
        for (const Split& split : result.splits) {
            if (split.source != SplitSource::Estimated) {
                continue;
            }
            const auto truth = outcome.race.truth.crossings.find(truth_key(result.tag, split.mat));
            if (truth == outcome.race.truth.crossings.end()) {
                continue;
            }
            total += std::abs(static_cast<double>(split.time_of_day - truth->second));
            ++counted;
        }
    }
    if (counted > 0) {
        EXPECT_LT(total / static_cast<double>(counted), 90'000.0)
            << "mean error of an interpolated split, in milliseconds";
    }
}

TEST(Engine, NoCrossingIsInventedForANonStarter) {
    const Outcome outcome = run(small_settings());
    for (const TagId tag : outcome.race.truth.non_starters) {
        const auto crossings = outcome.crossings.find(tag);
        const bool stray = crossings != outcome.crossings.end() && !crossings->second.empty();
        if (!stray) {
            const auto result =
                std::find_if(outcome.results.begin(), outcome.results.end(),
                             [tag](const Result& candidate) { return candidate.tag == tag; });
            ASSERT_NE(result, outcome.results.end());
            EXPECT_EQ(result->status, ResultStatus::DidNotStart);
        }
    }
}

}  // namespace
}  // namespace rt
