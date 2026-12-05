#pragma once

#include <string>
#include <vector>

#include "rjp/network.hpp"

namespace rjp::fixtures {

/// Small hand-made timetable with known answers.
///
///   A --T1--> B --T1--> C --T5--> D ~~walk 5m~~ E
///   B --T2 (too tight at B)--> D,  B --T3--> D,  A --T4 (direct, slow)--> D,  D --T6--> A
///
/// B has a 5-minute minimum change; every other station 2 minutes.
inline Network toy_network() {
    std::vector<Station> stations{{"AAA", "Alpha", minutes(2)},
                                  {"BBB", "Bravo", minutes(5)},
                                  {"CCC", "Charlie", minutes(2)},
                                  {"DDD", "Delta", minutes(2)},
                                  {"EEE", "Echo", minutes(2)}};
    auto st = [](StationId s, int h, int m) { return StopTime{s, hms(h, m), hms(h, m)}; };
    std::vector<Trip> trips{
        {"T1", "XX", {st(0, 8, 0), st(1, 8, 30), st(2, 9, 0)}},
        {"T2", "XX", {st(1, 8, 33), st(3, 9, 10)}},
        {"T3", "XX", {st(1, 8, 40), st(3, 9, 20)}},
        {"T4", "YY", {st(0, 8, 10), st(3, 9, 30)}},
        {"T5", "YY", {st(2, 9, 5), st(3, 9, 15)}},
        {"T6", "YY", {st(3, 9, 40), st(0, 10, 30)}},
    };
    std::vector<Footpath> paths{{3, 4, minutes(5)}, {4, 3, minutes(5)}};
    auto net = Network::build(std::move(stations), std::move(trips), std::move(paths));
    return std::move(net).value();
}

inline StationId sid(const Network& net, const std::string& code) {
    return *net.find_station(code);
}

}  // namespace rjp::fixtures
