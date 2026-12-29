#include "rt/simulator.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "rt/rng.hpp"

namespace rt {
namespace {

constexpr std::array<std::string_view, 24> kFirstNames{
    "Aisha", "Callum", "Niamh", "Owen",  "Priya",   "Rhys",   "Freya",  "Idris",
    "Marta", "Eoin",   "Sian",  "Tomas", "Bethan",  "Kwame",  "Lucy",   "Hamza",
    "Fiona", "Gareth", "Nadia", "Seren", "Dominik", "Esther", "Joseph", "Ruth"};

constexpr std::array<std::string_view, 20> kSurnames{
    "Abbott",  "Brennan",   "Chadwick", "Dalgleish",  "Entwistle", "Fairhurst",  "Gledhill",
    "Hollins", "Ibrahim",   "Jarrett",  "Kowalski",   "Lathwell",  "Merrifield", "Nkemelu",
    "Ogilvie", "Pritchard", "Quigley",  "Ramsbottom", "Skelton",   "Thurlow"};

constexpr std::array<std::string_view, 12> kClubs{
    "Marshgate Harriers", "Pennine Road Runners", "Brindle Fell AC",    "Calder Valley Striders",
    "Saltwick Joggers",   "Lune Valley AC",       "Thornbeck Trotters", "Dovestone Runners",
    "Ribblehead AC",      "Greystone Pacers",     "Westburn Triathlon", "Oldfield Athletic"};

constexpr std::array<std::string_view, 10> kCategories{"SM",   "SW",   "V40M", "V40W", "V50M",
                                                       "V50W", "V60M", "V60W", "U20M", "U20W"};

/// How a mat's cheap clock differs from the reference.
struct MatClock {
    double offset_ms = 0.0;
    double drift_ppm = 0.0;
    /// A clock that steps at a point in the race, which no straight line can describe.
    Millis jump_at = 0;
    double jump_ms = 0.0;

    [[nodiscard]] double offset_at(Millis true_time) const {
        return offset_ms + (jump_at > 0 && true_time >= jump_at ? jump_ms : 0.0);
    }

    /// The time this mat would put on an event that really happened at `true_time`.
    [[nodiscard]] Millis device_time_for(Millis true_time) const {
        const double adjusted =
            (static_cast<double>(true_time) - offset_at(true_time)) / (1.0 + drift_ppm * 1e-6);
        return static_cast<Millis>(std::llround(adjusted));
    }
};

std::string make_name(Rng& rng) {
    const auto first = kFirstNames[rng.below(static_cast<std::uint32_t>(kFirstNames.size()))];
    const auto last = kSurnames[rng.below(static_cast<std::uint32_t>(kSurnames.size()))];
    return std::string(first) + " " + std::string(last);
}

/// One crossing's worth of antenna reports.
void emit_reads(Rng& rng, TagId tag, const Mat& mat, Millis true_time, const MatClock& clock,
                std::vector<TagRead>& out) {
    const std::uint32_t count = 3 + rng.below(12);
    // A chip answers repeatedly while it is in the field: the reads spread over a second or two
    // and the strongest sits in the middle, right under the gantry.
    const double spread_ms = rng.between(300.0, 2500.0);
    for (std::uint32_t index = 0; index < count; ++index) {
        const double position = static_cast<double>(index) / static_cast<double>(count);
        TagRead read;
        read.tag = tag;
        read.mat = mat.id;
        read.antenna = static_cast<std::uint8_t>(rng.below(4));
        const double from_centre = std::abs(position - 0.5) * 2.0;
        read.rssi_dbm = static_cast<std::int16_t>(
            std::llround(-42.0 - from_centre * 28.0 + rng.normal() * 2.0));
        const auto moment = true_time + static_cast<Millis>(std::llround(position * spread_ms));
        read.device_time = clock.device_time_for(moment);
        out.push_back(read);
    }
}

}  // namespace

std::uint64_t truth_key(TagId tag, MatId mat) {
    return (static_cast<std::uint64_t>(tag) << 16U) | static_cast<std::uint64_t>(mat);
}

Course marshgate_course() {
    Course course;
    course.name = "Marshgate Half Marathon";
    course.gun_time = 9 * kMillisPerHour + 30 * kMillisPerMinute;
    course.cut_off = 3 * kMillisPerHour + 30 * kMillisPerMinute;
    course.fastest_metres_per_second = 6.6;  // A little inside the world record pace.
    course.mats = {
        Mat{1, "Start", 0.0, true, 10 * kMillisPerSecond},
        Mat{2, "5K", 5000.0, true, 6 * kMillisPerSecond},
        Mat{3, "10K", 10000.0, true, 6 * kMillisPerSecond},
        Mat{4, "Quayside 15K", 15000.0, false, 6 * kMillisPerSecond},
        Mat{5, "18K", 18000.0, true, 6 * kMillisPerSecond},
        Mat{6, "Finish", 21097.0, true, 8 * kMillisPerSecond},
    };
    return course;
}

SimulatedRace simulate_race(const Course& course, const RaceSettings& settings) {
    SimulatedRace race;
    race.archive.course = course;
    Rng rng(settings.seed);

    // ---- Mat clocks and their sync pulses -------------------------------------------------
    std::vector<MatClock> clocks(course.mats.size());
    const MatId jumping_mat = course.mats.size() > 2 ? course.mats[2].id : 0;
    for (std::size_t index = 0; index < course.mats.size(); ++index) {
        MatClock& clock = clocks[index];
        clock.offset_ms = rng.between(-4000.0, 4000.0);
        clock.drift_ppm = rng.between(-80.0, 80.0);
        if (settings.one_mat_clock_jumps && course.mats[index].id == jumping_mat) {
            clock.jump_at = course.gun_time + 70 * kMillisPerMinute;
            clock.jump_ms = 1400.0;
            race.truth.broken_clocks.push_back(course.mats[index].id);
        }
        std::vector<SyncSample> samples;
        for (int pulse = 0; pulse < 10; ++pulse) {
            const Millis true_time =
                course.gun_time - 20 * kMillisPerMinute + pulse * 25 * kMillisPerMinute;
            SyncSample sample;
            sample.true_time = true_time;
            sample.device_time = clock.device_time_for(true_time) +
                                 static_cast<Millis>(std::llround(rng.normal() * 12.0));
            samples.push_back(sample);
        }
        race.archive.syncs.emplace(course.mats[index].id, std::move(samples));
    }

    // ---- The field --------------------------------------------------------------------
    std::vector<Entrant> entrants;
    entrants.reserve(settings.entrants + settings.relay_teams * 4);
    for (std::uint32_t index = 0; index < settings.entrants; ++index) {
        Entrant entrant;
        entrant.tag = 100000 + index;
        entrant.bib = index + 1;
        entrant.name = make_name(rng);
        entrant.club =
            rng.chance(0.55)
                ? std::string(kClubs[rng.below(static_cast<std::uint32_t>(kClubs.size()))])
                : std::string();
        entrant.category =
            std::string(kCategories[rng.below(static_cast<std::uint32_t>(kCategories.size()))]);
        entrant.elite = index < 40;
        entrants.push_back(std::move(entrant));
    }
    const std::size_t relay_legs = course.mats.size() - 1;
    for (std::uint32_t team = 0; team < settings.relay_teams; ++team) {
        for (std::uint32_t leg = 0; leg < relay_legs; ++leg) {
            Entrant entrant;
            entrant.tag = 900000 + team * 10 + leg;
            entrant.bib = 900000 + team * 10 + leg;
            entrant.name = make_name(rng);
            entrant.club = std::string(kClubs[team % kClubs.size()]) + " Relay";
            entrant.category = "RELAY";
            entrant.division = Division::Relay;
            entrant.team = 1 + team;
            entrant.leg = static_cast<std::uint8_t>(leg + 1);
            entrants.push_back(std::move(entrant));
        }
    }

    // ---- Who does what ------------------------------------------------------------------
    std::vector<bool> starts(entrants.size(), true);
    std::vector<std::size_t> stops_at(entrants.size(), course.mats.size());
    for (std::size_t index = 0; index < entrants.size(); ++index) {
        if (entrants[index].division == Division::Relay) {
            continue;
        }
        if (rng.chance(settings.did_not_start)) {
            starts[index] = false;
            race.truth.non_starters.push_back(entrants[index].tag);
        } else if (rng.chance(settings.did_not_finish)) {
            stops_at[index] = 1 + rng.below(static_cast<std::uint32_t>(course.mats.size() - 2));
            race.truth.non_finishers.push_back(entrants[index].tag);
        }
    }

    std::vector<bool> cuts_course(entrants.size(), false);
    for (std::uint32_t cheat = 0; cheat < settings.course_cutters; ++cheat) {
        const std::uint32_t index = rng.below(settings.entrants);
        if (starts[index] && stops_at[index] == course.mats.size()) {
            cuts_course[index] = true;
            race.truth.course_cutters.push_back(entrants[index].tag);
        }
    }
    std::vector<bool> cloned(entrants.size(), false);
    for (std::uint32_t clone = 0; clone < settings.cloned_tags; ++clone) {
        const std::uint32_t index = rng.below(settings.entrants);
        if (starts[index] && stops_at[index] == course.mats.size() && !cuts_course[index]) {
            cloned[index] = true;
            race.truth.cloned_tags.push_back(entrants[index].tag);
        }
    }

    // ---- Run the race ---------------------------------------------------------------------
    // When each relay team's next leg may start: a leg begins when the one before it hands over.
    std::unordered_map<std::uint32_t, Millis> handover;
    std::vector<TagRead> reads;
    reads.reserve(static_cast<std::size_t>(entrants.size()) * course.mats.size() * 8);
    const double total_metres = course.distance_metres();

    for (std::size_t index = 0; index < entrants.size(); ++index) {
        const Entrant& entrant = entrants[index];
        if (!starts[index]) {
            continue;
        }

        // Target finish: most of a mass field is between 1:20 and 2:40, with a long tail.
        const double minutes = entrant.division == Division::Relay
                                   ? std::clamp(26.0 + rng.normal() * 5.0, 14.0, 60.0)
                                   : std::clamp(105.0 * std::exp(rng.normal() * 0.22), 62.0, 205.0);
        const double seconds_total = minutes * 60.0;
        const double metres_per_second =
            entrant.division == Division::Relay
                ? (total_metres / static_cast<double>(relay_legs)) / seconds_total
                : total_metres / seconds_total;

        // Crowding: a runner starting at the back takes minutes to reach the line.
        const double start_delay_s =
            entrant.elite ? rng.between(0.0, 4.0) : rng.between(5.0, 60.0) + rng.uniform() * 540.0;
        Millis time_at_mat =
            course.gun_time + static_cast<Millis>(std::llround(start_delay_s * 1000.0));

        std::size_t first_mat = 0;
        std::size_t last_mat = course.mats.size() - 1;
        if (entrant.division == Division::Relay) {
            first_mat = entrant.leg - 1U;
            last_mat = first_mat + 1;
            const auto waiting = handover.find(entrant.team);
            time_at_mat =
                waiting == handover.end()
                    ? course.gun_time +
                          static_cast<Millis>(std::llround(rng.between(0.0, 30.0) * 1000.0))
                    : waiting->second +
                          static_cast<Millis>(std::llround(rng.between(2.0, 8.0) * 1000.0));
            if (entrant.leg > 1 && rng.chance(settings.early_handovers)) {
                // Set off before their team-mate arrived: two runners on the course at once,
                // which the engine should notice from the leg times alone.
                time_at_mat -= static_cast<Millis>(std::llround(rng.between(40.0, 150.0) * 1000.0));
            }
        }

        for (std::size_t mat_index = first_mat; mat_index <= last_mat; ++mat_index) {
            if (mat_index > stops_at[index]) {
                break;
            }
            if (mat_index > first_mat) {
                const double segment_metres =
                    course.mats[mat_index].metres - course.mats[mat_index - 1].metres;
                // Runners slow down as the race goes on, and no two kilometres are the same.
                const double fade = 1.0 + 0.10 * (course.mats[mat_index].metres / total_metres);
                const double noise = std::clamp(1.0 + rng.normal() * 0.05, 0.80, 1.30);
                double segment_seconds = segment_metres / metres_per_second * fade * noise;
                if (cuts_course[index] && mat_index + 2 >= last_mat) {
                    // Left the course after 15K and rejoined near the finish, saving about
                    // three kilometres: the pace is still believable in itself, which is what
                    // makes this hard to catch.
                    segment_seconds *= 0.42;
                }
                time_at_mat += static_cast<Millis>(std::llround(segment_seconds * 1000.0));
            }

            const bool skipped_by_cheat = cuts_course[index] && mat_index + 1 == last_mat;
            race.truth.crossings[truth_key(entrant.tag, course.mats[mat_index].id)] = time_at_mat;
            if (mat_index == last_mat && entrant.division != Division::Relay) {
                race.truth.chip_times[entrant.tag] =
                    time_at_mat - race.truth.crossings[truth_key(entrant.tag, course.mats[0].id)];
            }

            if (entrant.division == Division::Relay && mat_index == last_mat) {
                handover[entrant.team] = time_at_mat;
            }
            if (skipped_by_cheat || rng.chance(settings.mat_miss)) {
                continue;  // The mat simply did not see them.
            }
            emit_reads(rng, entrant.tag, course.mats[mat_index], time_at_mat, clocks[mat_index],
                       reads);
            if (cloned[index]) {
                // A second runner wearing a chip with the same number, half an hour behind.
                emit_reads(rng, entrant.tag, course.mats[mat_index],
                           time_at_mat + 32 * kMillisPerMinute, clocks[mat_index], reads);
            }
        }
    }

    // Chips in a bag by the gantry, or a spectator wearing last year's number.
    const auto stray_count =
        static_cast<std::uint32_t>(static_cast<double>(reads.size()) * settings.stray_reads);
    for (std::uint32_t stray = 0; stray < stray_count; ++stray) {
        const std::size_t who = rng.below(static_cast<std::uint32_t>(entrants.size()));
        const std::size_t mat_index = rng.below(static_cast<std::uint32_t>(course.mats.size()));
        const Millis when =
            course.gun_time + static_cast<Millis>(rng.below(3 * 60 * 60)) * kMillisPerSecond;
        TagRead read;
        read.tag = entrants[who].tag;
        read.mat = course.mats[mat_index].id;
        read.antenna = static_cast<std::uint8_t>(rng.below(4));
        read.rssi_dbm = static_cast<std::int16_t>(-78 + static_cast<int>(rng.below(8)));
        read.device_time = clocks[mat_index].device_time_for(when);
        reads.push_back(read);
    }

    // ---- Delivery order --------------------------------------------------------------------
    // Mats send over a mobile connection that drops. Reads arrive roughly in time order, with
    // batches minutes late. Sorting by a jittered key reproduces that without pretending the
    // engine will ever see a tidy stream.
    std::vector<std::pair<Millis, std::size_t>> order;
    order.reserve(reads.size());
    for (std::size_t index = 0; index < reads.size(); ++index) {
        const Millis jitter = static_cast<Millis>(
            rng.below(static_cast<std::uint32_t>(settings.delivery_jitter + 1)));
        order.emplace_back(reads[index].device_time + jitter, index);
    }
    std::sort(order.begin(), order.end());
    std::vector<TagRead> delivered;
    delivered.reserve(reads.size());
    for (const auto& [key, index] : order) {
        (void)key;
        delivered.push_back(reads[index]);
    }

    race.archive.entrants = std::move(entrants);
    race.archive.reads = std::move(delivered);
    return race;
}

}  // namespace rt
