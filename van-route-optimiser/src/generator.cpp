#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <numbers>

#include "vro/data.hpp"
#include "vro/rng.hpp"

namespace vro {

namespace {

struct Town {
    const char* name;
    double lat;
    double lon;
    double weight;  ///< share of drops
    double spread;  ///< km, standard deviation of the scatter around the centre
};

constexpr std::array<Town, 11> kTowns{{
    {"Northampton", 52.2405, -0.9027, 30.0, 3.5},
    {"Rugby", 52.3709, -1.2650, 12.0, 2.0},
    {"Daventry", 52.2567, -1.1617, 8.0, 1.5},
    {"Wellingborough", 52.3025, -0.6940, 10.0, 2.0},
    {"Kettering", 52.3980, -0.7250, 10.0, 2.0},
    {"Banbury", 52.0629, -1.3398, 10.0, 2.0},
    {"Leamington Spa", 52.2852, -1.5200, 10.0, 2.0},
    {"Market Harborough", 52.4775, -0.9208, 6.0, 1.5},
    {"Towcester", 52.1340, -0.9910, 4.0, 1.0},
    {"Brackley", 52.0320, -1.1470, 4.0, 1.0},
    {"Lutterworth", 52.4560, -1.2000, 3.0, 1.0},
}};
constexpr double kRuralWeight = 8.0;

Location offset(Location c, double dx_km, double dy_km) {
    constexpr double kKmPerDegree = 111.2;
    return {c.lat + dy_km / kKmPerDegree,
            c.lon + dx_km / (kKmPerDegree * std::cos(c.lat * std::numbers::pi / 180.0))};
}

}  // namespace

DeliveryDay generate_day(const GeneratorConfig& config) {
    Rng rng(config.seed);
    const Fleet& fleet = config.fleet;
    DeliveryDay day;
    day.depot = {"DEPOT", "Daventry (DIRFT hub)", {52.2930, -1.1790},
                 0,       fleet.shift_start,      fleet.shift_end,
                 0};

    double total_weight = kRuralWeight;
    for (const auto& t : kTowns) total_weight += t.weight;
    const Seconds last_start = fleet.shift_end - minutes(15);

    for (int i = 1; i <= config.customers; ++i) {
        Stop s;
        char id[16];
        std::snprintf(id, sizeof id, "C%04d", i);
        s.id = id;

        double pick = rng.uniform() * total_weight;
        const Town* town = nullptr;
        for (const auto& t : kTowns) {
            pick -= t.weight;
            if (pick < 0.0) {
                town = &t;
                break;
            }
        }
        if (town != nullptr) {
            s.town = town->name;
            s.loc = offset({town->lat, town->lon}, rng.normal(0.0, town->spread),
                           rng.normal(0.0, town->spread));
        } else {
            s.town = "Rural";
            s.loc = {52.02 + rng.uniform() * 0.48, -1.55 + rng.uniform() * 0.88};
        }

        const bool business = rng.chance(0.28);
        if (business) {
            s.demand = 4 + rng.uniform_int(0, 20);
            if (rng.chance(0.05)) s.demand += 30;  // pallet-sized consignment
            s.demand = std::min(s.demand, fleet.capacity / 2);
            s.service = 300 + 25 * s.demand;
            s.ready = std::max(fleet.shift_start, hours(9));
            s.due = rng.chance(0.2) ? hours(12) : hours(17);  // goods-in closes at noon or 5pm
        } else {
            s.demand = 1;
            while (s.demand < 6 && rng.chance(0.45)) ++s.demand;
            s.service = 120 + 20 * s.demand;
            const double w = rng.uniform();
            if (w < 0.60) {
                s.ready = fleet.shift_start;
                s.due = last_start;
            } else if (w < 0.82) {
                s.ready = fleet.shift_start;
                s.due = hours(12);
            } else if (w < 0.95) {
                s.ready = hours(12);
                s.due = last_start;
            } else {  // paid one-hour slot
                s.ready = hours(rng.uniform_int(9, 16));
                s.due = s.ready + hours(1);
            }
        }
        s.ready = std::clamp(s.ready, fleet.shift_start, fleet.shift_end);
        s.due = std::clamp(s.due, s.ready, fleet.shift_end);
        day.customers.push_back(std::move(s));
    }
    return day;
}

}  // namespace vro
