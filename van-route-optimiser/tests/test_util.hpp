#pragma once

#include <cmath>
#include <vector>

#include "vro/data.hpp"
#include "vro/instance.hpp"
#include "vro/rng.hpp"

namespace vro::fixtures {

struct Point {
    double x;  ///< metres
    double y;
    int demand = 1;
    Seconds ready = hours(8);
    Seconds due = hours(18);
    Seconds service = 0;
};

/// A plane with Euclidean distances and a van doing 10 m/s, so times are easy to work out
/// by hand. The depot is at the origin.
inline Instance plane(const std::vector<Point>& pts, Fleet fleet = {}) {
    Stop depot{"D", "depot", {}, 0, fleet.shift_start, fleet.shift_end, 0};
    std::vector<Stop> customers;
    std::vector<Point> all{{0, 0}};
    for (std::size_t i = 0; i < pts.size(); ++i) {
        const auto& p = pts[i];
        customers.push_back(
            {"C" + std::to_string(i + 1), "town", {}, p.demand, p.ready, p.due, p.service});
        all.push_back(p);
    }
    const std::size_t n = all.size();
    std::vector<std::int64_t> metres(n * n);
    std::vector<Seconds> travel(n * n);
    for (std::size_t i = 0; i < n; ++i) {
        for (std::size_t j = 0; j < n; ++j) {
            const double d = std::hypot(all[i].x - all[j].x, all[i].y - all[j].y);
            metres[i * n + j] = std::llround(d);
            travel[i * n + j] = static_cast<Seconds>(std::lround(d / 10.0));
        }
    }
    auto inst = Instance::from_matrices(depot, customers, fleet, metres, travel);
    return std::move(inst).value();
}

/// A random plane instance with mixed windows, for property tests.
inline Instance random_plane(std::uint64_t seed, int n, Fleet fleet = {}) {
    Rng rng(seed);
    std::vector<Point> pts;
    for (int i = 0; i < n; ++i) {
        Point p{rng.uniform() * 40000 - 20000, rng.uniform() * 40000 - 20000};
        p.demand = rng.uniform_int(1, 30);
        p.service = rng.uniform_int(60, 600);
        if (rng.chance(0.4)) {
            p.ready = hours(rng.uniform_int(8, 15));
            p.due = p.ready + hours(rng.uniform_int(1, 3));
        }
        pts.push_back(p);
    }
    return plane(pts, fleet);
}

/// The realistic generated day, small enough for sanitizer builds.
inline Instance generated(int customers, std::uint64_t seed = 7, Fleet fleet = {}) {
    GeneratorConfig cfg;
    cfg.customers = customers;
    cfg.seed = seed;
    cfg.fleet = fleet;
    DeliveryDay day = generate_day(cfg);
    return std::move(Instance::create(day.depot, day.customers, fleet)).value();
}

}  // namespace vro::fixtures
