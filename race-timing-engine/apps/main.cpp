#include <algorithm>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "rt/integrity.hpp"
#include "rt/leaderboard.hpp"
#include "rt/pipeline.hpp"
#include "rt/report.hpp"
#include "rt/results.hpp"
#include "rt/simulator.hpp"
#include "rt/snapshot.hpp"

namespace {

using rt::Millis;
using Clock = std::chrono::steady_clock;

double seconds_since(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

struct Options {
    std::string command = "time";
    std::uint32_t entrants = 12000;
    std::uint64_t seed = 20261229;
    std::size_t workers = 4;
    std::size_t queue = 4096;
    rt::BibNumber bib = 0;
    std::string archive_path = "marshgate.rtarc";
};

std::optional<long long> to_number(std::string_view text) {
    long long value = 0;
    const auto result = std::from_chars(text.data(), text.data() + text.size(), value);
    if (result.ec != std::errc() || result.ptr != text.data() + text.size()) {
        return std::nullopt;
    }
    return value;
}

Options parse(int argc, char** argv) {
    Options options;
    std::vector<std::string_view> args(argv + 1, argv + argc);
    std::size_t index = 0;
    if (!args.empty() && !args[0].starts_with("--")) {
        options.command = std::string(args[0]);
        ++index;
    }
    for (; index < args.size(); ++index) {
        const std::string_view flag = args[index];
        const auto value = index + 1 < args.size() ? to_number(args[index + 1]) : std::nullopt;
        if (flag == "--entrants" && value) {
            options.entrants = static_cast<std::uint32_t>(*value);
            ++index;
        } else if (flag == "--seed" && value) {
            options.seed = static_cast<std::uint64_t>(*value);
            ++index;
        } else if (flag == "--workers" && value) {
            options.workers = static_cast<std::size_t>(*value);
            ++index;
        } else if (flag == "--queue" && value) {
            options.queue = static_cast<std::size_t>(*value);
            ++index;
        } else if (flag == "--bib" && value) {
            options.bib = static_cast<rt::BibNumber>(*value);
            ++index;
        } else if (flag == "--archive" && index + 1 < args.size()) {
            options.archive_path = std::string(args[index + 1]);
            ++index;
        } else {
            std::cerr << "unknown or incomplete option: " << flag << "\n";
            std::exit(2);
        }
    }
    return options;
}

/// Everything the engine produces for one race, so the commands can share the work.
struct Timed {
    rt::SimulatedRace race;
    std::unordered_map<rt::MatId, rt::ClockModel> clocks;
    std::vector<rt::MatId> untrusted;
    std::unordered_map<rt::TagId, std::vector<rt::Split>> crossings;
    std::vector<rt::Result> results;
    rt::PipelineStats stats;
    double simulate_seconds = 0.0;
    double ingest_seconds = 0.0;
    double build_seconds = 0.0;
};

std::unordered_map<rt::MatId, rt::ClockModel> fit_clocks(const rt::RaceArchive& archive) {
    std::unordered_map<rt::MatId, rt::ClockModel> clocks;
    for (const auto& [mat, samples] : archive.syncs) {
        clocks.emplace(mat, rt::ClockModel::fit(samples));
    }
    return clocks;
}

std::vector<rt::Result> rebuild(const rt::RaceArchive& archive,
                                const std::unordered_map<rt::MatId, rt::ClockModel>& clocks,
                                const std::vector<rt::MatId>& untrusted,
                                std::unordered_map<rt::TagId, std::vector<rt::Split>>* crossings,
                                std::size_t workers, std::size_t queue, rt::PipelineStats* stats) {
    rt::IngestPipeline pipeline(archive.course, clocks, archive.entrants, workers, queue);
    pipeline.submit(archive.reads);
    auto built = pipeline.finish();
    if (stats != nullptr) {
        *stats = pipeline.stats();
    }

    rt::ResultBuilder builder(archive.course, archive.entrants);
    for (const rt::MatId mat : untrusted) {
        builder.set_clock_untrusted(mat);
    }
    std::vector<rt::Result> results = builder.build(built);
    if (crossings != nullptr) {
        *crossings = std::move(built);
    }
    return results;
}

Timed run_race(const Options& options) {
    Timed timed;
    rt::RaceSettings settings;
    settings.seed = options.seed;
    settings.entrants = options.entrants;
    settings.relay_teams = std::max<std::uint32_t>(options.entrants / 80, 4);

    const auto simulate_start = Clock::now();
    timed.race = rt::simulate_race(rt::marshgate_course(), settings);
    timed.simulate_seconds = seconds_since(simulate_start);

    timed.clocks = fit_clocks(timed.race.archive);
    for (const rt::Mat& mat : timed.race.archive.course.mats) {
        const auto clock = timed.clocks.find(mat.id);
        if (clock != timed.clocks.end() && !clock->second.trustworthy()) {
            timed.untrusted.push_back(mat.id);
        }
    }

    const auto ingest_start = Clock::now();
    rt::IngestPipeline pipeline(timed.race.archive.course, timed.clocks,
                                timed.race.archive.entrants, options.workers, options.queue);
    pipeline.submit(timed.race.archive.reads);
    timed.crossings = pipeline.finish();
    timed.stats = pipeline.stats();
    timed.ingest_seconds = seconds_since(ingest_start);

    const auto build_start = Clock::now();
    rt::ResultBuilder builder(timed.race.archive.course, timed.race.archive.entrants);
    for (const rt::MatId mat : timed.untrusted) {
        builder.set_clock_untrusted(mat);
    }
    timed.results = builder.build(timed.crossings);
    timed.build_seconds = seconds_since(build_start);
    return timed;
}

rt::Leaderboard fill_leaderboard(const Timed& timed) {
    rt::Leaderboard board;
    std::map<rt::TagId, const rt::Entrant*> entrants;
    for (const rt::Entrant& entrant : timed.race.archive.entrants) {
        entrants[entrant.tag] = &entrant;
    }
    std::vector<const rt::Result*> finishers;
    for (const rt::Result& result : timed.results) {
        if (result.status == rt::ResultStatus::Finished) {
            finishers.push_back(&result);
        }
    }
    // A live feed hands out places in finishing order, so the board is filled that way too.
    std::sort(finishers.begin(), finishers.end(),
              [](const rt::Result* left, const rt::Result* right) {
                  return left->splits.back().time_of_day < right->splits.back().time_of_day;
              });
    for (const rt::Result* result : finishers) {
        const auto entrant = entrants.find(result->tag);
        if (entrant != entrants.end() && entrant->second->division != rt::Division::Relay) {
            board.add(*entrant->second, *result);
        }
    }
    return board;
}

void print_header(const Timed& timed) {
    const rt::Course& course = timed.race.archive.course;
    std::cout << course.name << ", " << timed.race.archive.entrants.size() << " entrants, "
              << timed.race.archive.reads.size() << " mat reads\n";
    std::cout << "gun at " << rt::format_time_of_day(course.gun_time) << ", " << course.mats.size()
              << " timing points over "
              << static_cast<long long>(std::llround(course.distance_metres())) << " m\n\n";
}

int command_time(const Options& options) {
    const Timed timed = run_race(options);
    print_header(timed);

    std::cout << "Reads\n";
    std::cout << "  accepted " << timed.stats.reads_accepted << ", crossings "
              << timed.stats.crossings << ", late reads " << timed.stats.late_reads
              << ", unknown chips " << timed.stats.reads_unknown_tag << "\n";
    std::cout
        << "  ingest "
        << rt::format_duration(static_cast<Millis>(std::llround(timed.ingest_seconds * 1000.0)))
        << " on " << options.workers << " workers ("
        << static_cast<long long>(std::llround(
               static_cast<double>(timed.race.archive.reads.size()) / timed.ingest_seconds))
        << " reads/s), results built in "
        << rt::format_duration(static_cast<Millis>(std::llround(timed.build_seconds * 1000.0)))
        << "\n\n";

    std::cout << "Results\n" << rt::render_totals(rt::summarise(timed.results)) << "\n";

    const rt::Leaderboard board = fill_leaderboard(timed);
    const std::vector<rt::Leaderboard::Placing> standings = board.standings();
    std::cout << "Leading finishers\n" << rt::render_results(standings, 10) << "\n";

    const std::vector<rt::Finding> findings = rt::audit_all(
        timed.race.archive.course, timed.race.archive.entrants, timed.results, timed.untrusted);
    std::cout << "Checks\n" << rt::render_findings(findings, 0) << "\n";

    if (!standings.empty()) {
        const rt::BibNumber bib = options.bib != 0 ? options.bib : standings.front().bib;
        for (const rt::Entrant& entrant : timed.race.archive.entrants) {
            if (entrant.bib != bib) {
                continue;
            }
            const auto result =
                std::find_if(timed.results.begin(), timed.results.end(),
                             [bib](const rt::Result& candidate) { return candidate.bib == bib; });
            if (result != timed.results.end()) {
                std::cout << rt::render_splits(timed.race.archive.course, entrant, *result);
            }
            break;
        }
    }
    return 0;
}

int command_clocks(const Options& options) {
    const Timed timed = run_race(options);
    print_header(timed);
    std::cout << "Mat clocks, fitted from ten sync pulses each\n";
    std::cout << "  mat              offset ms   drift ppm   pieces   worst residual   usable\n";
    for (const rt::Mat& mat : timed.race.archive.course.mats) {
        const auto clock = timed.clocks.find(mat.id);
        if (clock == timed.clocks.end()) {
            continue;
        }
        std::printf("  %-16s %9.1f %11.1f %8zu %16lld   %s\n", mat.name.c_str(),
                    clock->second.offset_ms(), clock->second.drift_ppm(),
                    clock->second.segments().size(),
                    static_cast<long long>(clock->second.worst_residual()),
                    clock->second.trustworthy() ? "yes" : "no, held for review");
    }

    // How close the corrected times are to what really happened.
    double worst = 0.0;
    double total = 0.0;
    std::size_t counted = 0;
    for (const auto& [tag, splits] : timed.crossings) {
        for (const rt::Split& split : splits) {
            const auto truth = timed.race.truth.crossings.find(rt::truth_key(tag, split.mat));
            if (truth == timed.race.truth.crossings.end()) {
                continue;
            }
            const double error = std::abs(static_cast<double>(split.time_of_day - truth->second));
            if (error > 60'000.0) {
                continue;  // A cloned chip's second crossing has no truth of its own.
            }
            worst = std::max(worst, error);
            total += error;
            ++counted;
        }
    }
    if (counted > 0) {
        std::printf(
            "\n  %zu crossings checked against the truth: mean error %.0f ms, worst %.0f ms\n",
            counted, total / static_cast<double>(counted), worst);
    }
    return 0;
}

int command_audit(const Options& options) {
    const Timed timed = run_race(options);
    print_header(timed);
    const std::vector<rt::Finding> findings = rt::audit_all(
        timed.race.archive.course, timed.race.archive.entrants, timed.results, timed.untrusted);
    std::cout << "Findings\n" << rt::render_findings(findings, 12) << "\n";

    // Did the checks catch what the simulator planted? A timing engine that flags everything is
    // no use, so the misses and the false alarms are both counted.
    const auto flagged = [&](rt::TagId tag, rt::ReviewFlag flag) {
        const auto result =
            std::find_if(timed.results.begin(), timed.results.end(),
                         [tag](const rt::Result& candidate) { return candidate.tag == tag; });
        return result != timed.results.end() && result->has_flag(flag);
    };

    std::size_t cutters_caught = 0;
    for (const rt::TagId tag : timed.race.truth.course_cutters) {
        if (flagged(tag, rt::ReviewFlag::ImpossiblePace) ||
            flagged(tag, rt::ReviewFlag::PaceOutOfKeeping) ||
            flagged(tag, rt::ReviewFlag::MissedMandatoryMat)) {
            ++cutters_caught;
        }
    }
    std::size_t clones_caught = 0;
    for (const rt::TagId tag : timed.race.truth.cloned_tags) {
        if (flagged(tag, rt::ReviewFlag::ClonedTag)) {
            ++clones_caught;
        }
    }
    std::cout << "Against what really happened\n";
    std::cout << "  course cutters caught   " << cutters_caught << " of "
              << timed.race.truth.course_cutters.size() << "\n";
    std::cout << "  cloned chips caught     " << clones_caught << " of "
              << timed.race.truth.cloned_tags.size() << "\n";
    std::size_t repaired = 0;
    for (const rt::MatId mat : timed.race.truth.broken_clocks) {
        const auto clock = timed.clocks.find(mat);
        if (clock != timed.clocks.end() && clock->second.segments().size() > 1 &&
            clock->second.trustworthy()) {
            ++repaired;
        }
    }
    std::cout << "  stepped clocks fitted   " << repaired << " of "
              << timed.race.truth.broken_clocks.size() << " in pieces, " << timed.untrusted.size()
              << " mats refused\n";

    // Accuracy of the published times, and of the estimates in particular.
    std::vector<double> chip_errors;
    double estimate_error = 0.0;
    std::size_t chip_counted = 0;
    std::size_t estimate_counted = 0;
    double worst_estimate = 0.0;
    for (const rt::Result& result : timed.results) {
        const auto truth = timed.race.truth.chip_times.find(result.tag);
        if (truth != timed.race.truth.chip_times.end() &&
            (result.status == rt::ResultStatus::Finished ||
             result.status == rt::ResultStatus::UnderReview) &&
            !result.provisional) {
            chip_errors.push_back(std::abs(static_cast<double>(result.chip_time - truth->second)));
            ++chip_counted;
        }
        for (const rt::Split& split : result.splits) {
            if (split.source != rt::SplitSource::Estimated) {
                continue;
            }
            const auto crossing =
                timed.race.truth.crossings.find(rt::truth_key(result.tag, split.mat));
            if (crossing == timed.race.truth.crossings.end()) {
                continue;
            }
            const double error =
                std::abs(static_cast<double>(split.time_of_day - crossing->second));
            estimate_error += error;
            worst_estimate = std::max(worst_estimate, error);
            ++estimate_counted;
        }
    }
    if (chip_counted > 0) {
        std::sort(chip_errors.begin(), chip_errors.end());
        const auto at = [&](double quantile) {
            return chip_errors[std::min(
                chip_errors.size() - 1,
                static_cast<std::size_t>(quantile * static_cast<double>(chip_errors.size())))];
        };
        const auto over_a_second = static_cast<std::size_t>(std::count_if(
            chip_errors.begin(), chip_errors.end(), [](double error) { return error > 1000.0; }));
        std::printf(
            "  chip times: %zu checked, median error %.0f ms, 99th %.0f ms, worst %.0f ms\n",
            chip_counted, at(0.5), at(0.99), chip_errors.back());
        std::printf("  %zu of them out by more than a second (a stray read taken for a crossing)\n",
                    over_a_second);
    }
    if (estimate_counted > 0) {
        std::printf("  estimated splits: %zu checked, mean error %.1f s, worst %.1f s\n",
                    estimate_counted,
                    estimate_error / static_cast<double>(estimate_counted) / 1000.0,
                    worst_estimate / 1000.0);
    }
    return 0;
}

int command_relay(const Options& options) {
    const Timed timed = run_race(options);
    print_header(timed);
    rt::ResultBuilder builder(timed.race.archive.course, timed.race.archive.entrants);
    const std::vector<rt::ResultBuilder::TeamResult> teams = builder.relay_teams(timed.results);
    std::cout << "Relay teams\n   pos  team  club                        elapsed   legs\n";
    std::size_t position = 0;
    for (const rt::ResultBuilder::TeamResult& team : teams) {
        if (position >= 10) {
            break;
        }
        ++position;
        std::printf("  %4zu  %4u  %-26s %9s   %u/%zu%s\n", position, team.team, team.club.c_str(),
                    rt::format_duration(team.elapsed).c_str(), team.legs_completed,
                    timed.race.archive.course.mats.size() - 1,
                    team.overlapping_legs ? "  two runners on the course" : "");
    }
    std::size_t complete = 0;
    std::size_t overlapping = 0;
    for (const rt::ResultBuilder::TeamResult& team : teams) {
        complete += team.complete ? 1 : 0;
        overlapping += team.overlapping_legs ? 1 : 0;
    }
    std::cout << "\n  " << complete << " of " << teams.size() << " teams completed every leg; "
              << overlapping << " handed over early\n";

    const rt::Leaderboard board = fill_leaderboard(timed);
    std::cout << "\nClub team race, first three to count\n"
              << rt::render_team_scores(board.team_scores(), 8);
    return 0;
}

int command_archive(const Options& options) {
    const Timed timed = run_race(options);
    print_header(timed);

    const auto save_start = Clock::now();
    rt::save_archive(options.archive_path, timed.race.archive);
    const double save_seconds = seconds_since(save_start);
    const auto size = std::filesystem::file_size(options.archive_path);

    const auto load_start = Clock::now();
    std::string error;
    const auto loaded = rt::load_archive(options.archive_path, &error);
    const double load_seconds = seconds_since(load_start);
    if (!loaded) {
        std::cerr << "archive did not load: " << error << "\n";
        return 1;
    }

    std::unordered_map<rt::TagId, std::vector<rt::Split>> replay_crossings;
    const auto replay_start = Clock::now();
    const std::vector<rt::Result> replayed =
        rebuild(*loaded, fit_clocks(*loaded), timed.untrusted, &replay_crossings, options.workers,
                options.queue, nullptr);
    const double replay_seconds = seconds_since(replay_start);

    std::size_t differences = 0;
    for (std::size_t index = 0; index < replayed.size() && index < timed.results.size(); ++index) {
        if (replayed[index].bib != timed.results[index].bib ||
            replayed[index].chip_time != timed.results[index].chip_time ||
            replayed[index].status != timed.results[index].status) {
            ++differences;
        }
    }

    std::printf("Archive\n  %s: %.1f MB, written in %.2f s, loaded in %.2f s\n",
                options.archive_path.c_str(), static_cast<double>(size) / (1024.0 * 1024.0),
                save_seconds, load_seconds);
    std::printf("  replayed in %.2f s: %zu of %zu results differ\n", replay_seconds, differences,
                timed.results.size());
    return differences == 0 ? 0 : 1;
}

int command_bench(const Options& options) {
    Timed timed = run_race(options);
    print_header(timed);
    std::printf("Ingestion of %zu reads\n  workers   seconds   reads/s   deepest queue   waits\n",
                timed.race.archive.reads.size());
    for (const std::size_t workers :
         {std::size_t{1}, std::size_t{2}, std::size_t{4}, std::size_t{8}}) {
        const auto start = Clock::now();
        rt::IngestPipeline pipeline(timed.race.archive.course, timed.clocks,
                                    timed.race.archive.entrants, workers, options.queue);
        pipeline.submit(timed.race.archive.reads);
        const auto crossings = pipeline.finish();
        const double elapsed = seconds_since(start);
        const rt::PipelineStats stats = pipeline.stats();
        std::printf("  %7zu   %7.3f   %7lld   %13zu   %5zu\n", workers, elapsed,
                    static_cast<long long>(std::llround(
                        static_cast<double>(timed.race.archive.reads.size()) / elapsed)),
                    stats.deepest_queue, stats.back_pressure_waits);
        if (crossings.size() != timed.crossings.size()) {
            std::cerr << "worker count changed the answer\n";
            return 1;
        }
    }

    // Places during the race: a Fenwick tree against sorting the field for every enquiry.
    std::vector<Millis> times;
    for (const rt::Result& result : timed.results) {
        if (result.status == rt::ResultStatus::Finished) {
            times.push_back(result.chip_time);
        }
    }
    rt::RankIndex index;
    const auto fenwick_start = Clock::now();
    for (const Millis time : times) {
        index.add(time);
        (void)index.place(time);
    }
    const double fenwick_seconds = seconds_since(fenwick_start);

    std::vector<Millis> sorted;
    sorted.reserve(times.size());
    const auto sort_start = Clock::now();
    for (const Millis time : times) {
        sorted.push_back(time);
        std::sort(sorted.begin(), sorted.end());
        const auto position = std::lower_bound(sorted.begin(), sorted.end(), time);
        (void)position;
    }
    const double sort_seconds = seconds_since(sort_start);

    std::printf("\nLive positions for %zu finishers, each asking their place as they cross\n",
                times.size());
    const auto each = static_cast<double>(std::max<std::size_t>(times.size(), 1));
    std::printf("  Fenwick tree   %8.4f s   (%6.0f ns each)\n", fenwick_seconds,
                fenwick_seconds * 1e9 / each);
    std::printf("  re-sort        %8.4f s   (%6.0f ns each)\n", sort_seconds,
                sort_seconds * 1e9 / each);
    std::printf("  results built in %.3f s, simulated in %.3f s\n", timed.build_seconds,
                timed.simulate_seconds);
    return 0;
}

int usage() {
    std::cout << "marshgate - a chip timing engine for mass-participation races\n\n"
                 "  marshgate time     [--entrants N] [--seed N] [--workers N] [--bib N]\n"
                 "  marshgate clocks   mat clock fits and the error they leave\n"
                 "  marshgate audit    every check, and what it caught\n"
                 "  marshgate relay    relay teams and the club team race\n"
                 "  marshgate archive  write, reload and replay the raw reads\n"
                 "  marshgate bench    ingestion and live positions\n";
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    const Options options = parse(argc, argv);
    try {
        if (options.command == "time") {
            return command_time(options);
        }
        if (options.command == "clocks") {
            return command_clocks(options);
        }
        if (options.command == "audit") {
            return command_audit(options);
        }
        if (options.command == "relay") {
            return command_relay(options);
        }
        if (options.command == "archive") {
            return command_archive(options);
        }
        if (options.command == "bench") {
            return command_bench(options);
        }
        return usage();
    } catch (const std::exception& problem) {
        std::cerr << "failed: " << problem.what() << "\n";
        return 1;
    }
}
