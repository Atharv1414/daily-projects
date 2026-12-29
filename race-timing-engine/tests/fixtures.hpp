#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "rt/model.hpp"

namespace rt::testing {

/// A three-mat course: start, a mandatory halfway mat and the finish, plus an optional mat.
inline Course small_course() {
    Course course;
    course.name = "Test 10K";
    course.gun_time = 9 * kMillisPerHour;
    course.cut_off = 2 * kMillisPerHour;
    course.fastest_metres_per_second = 6.6;
    course.mats = {
        Mat{1, "Start", 0.0, true, 6 * kMillisPerSecond},
        Mat{2, "2.5K", 2500.0, false, 6 * kMillisPerSecond},
        Mat{3, "5K", 5000.0, true, 6 * kMillisPerSecond},
        Mat{4, "Finish", 10000.0, true, 6 * kMillisPerSecond},
    };
    return course;
}

inline Entrant runner(TagId tag, BibNumber bib, std::string category = "SM",
                      std::string club = "Test AC") {
    Entrant entrant;
    entrant.tag = tag;
    entrant.bib = bib;
    entrant.name = "Runner " + std::to_string(bib);
    entrant.club = std::move(club);
    entrant.category = std::move(category);
    return entrant;
}

inline Split measured(MatId mat, Millis time_of_day, std::uint16_t reads = 5) {
    Split split;
    split.mat = mat;
    split.time_of_day = time_of_day;
    split.source = SplitSource::Measured;
    split.reads = reads;
    split.best_rssi_dbm = -45;
    return split;
}

/// Minutes and seconds after nine o'clock, as a time of day.
inline Millis at(long long minutes, long long seconds = 0) {
    return 9 * kMillisPerHour + minutes * kMillisPerMinute + seconds * kMillisPerSecond;
}

}  // namespace rt::testing
