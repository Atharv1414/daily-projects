#include "cat/region.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>

#include "cat/distributions.hpp"
#include "cat/rng.hpp"

namespace cat {

namespace {

constexpr std::uint32_t kRivers = 3;
constexpr std::uint32_t kReachesPerRiver = 4;
constexpr std::uint32_t kCoastWidth = 8;
constexpr std::uint32_t kCoastSegments = 3;

struct RiverShape {
    double base;
    double amplitude;
    double period;
    double phase;
};

constexpr std::array<RiverShape, kRivers> kRiverShapes{{
    {24.0, 6.0, 19.0, 0.3},
    {56.0, 9.0, 27.0, 1.7},
    {86.0, 5.0, 15.0, 4.1},
}};

double river_y(std::uint32_t river, double x) {
    const auto& s = kRiverShapes[river];
    return s.base + s.amplitude * std::sin(x / s.period + s.phase);
}

/// Per-cell noise in [0, 1) that doesn't depend on generation order.
double cell_noise(std::uint64_t seed, std::uint64_t cell, std::uint64_t salt) {
    return static_cast<double>(splitmix64(seed ^ splitmix64(cell * 0x9E37ULL + salt)) >> 11U) *
           0x1.0p-53;
}

double log_uniform(Rng& rng, double lo, double hi) {
    return std::exp(std::log(lo) + rng.uniform() * (std::log(hi) - std::log(lo)));
}

std::vector<double> sorted_return_periods(Rng& rng, std::uint32_t n, double lo, double hi) {
    std::vector<double> rps(n);
    for (auto& t : rps) t = log_uniform(rng, lo, hi);
    std::sort(rps.begin(), rps.end());
    for (std::size_t i = 1; i < rps.size(); ++i) {
        rps[i] = std::max(rps[i], std::nextafter(rps[i - 1], 1e12));
    }
    return rps;
}

std::uint32_t clamp_coord(double v, std::uint32_t limit) {
    return static_cast<std::uint32_t>(std::clamp(v, 0.0, static_cast<double>(limit - 1)));
}

std::vector<Town> make_towns(const RegionConfig& cfg) {
    // Hand-placed so most towns grew up on a river crossing, as real ones did.
    struct Seed {
        const char* name;
        double fx;
        int river;
        double offset;
        double radius;
        double weight;
        double defence;
        double value;
    };
    constexpr std::array<Seed, 9> seeds{{
        {"Wexford Bridge", 0.22, 0, 6.0, 6.0, 0.13, 75.0, 1.00},
        {"Marlow Fen", 0.48, 0, -5.0, 5.0, 0.08, 0.0, 0.85},
        {"Castlebury", 0.30, 1, 7.5, 9.0, 0.24, 100.0, 1.25},
        {"Hethersett", 0.62, 1, 6.5, 6.0, 0.12, 50.0, 1.05},
        {"Ashby Wold", 0.15, 2, -7.0, 5.0, 0.07, 0.0, 1.10},
        {"Saltcote", 0.93, 1, 5.5, 7.0, 0.14, 200.0, 0.95},
        {"Penhallow", 0.91, 2, -4.0, 4.0, 0.06, 0.0, 0.90},
        {"Ravensmere", 0.70, 2, 8.0, 5.0, 0.09, 0.0, 1.15},
        {"Kettleby", 0.40, -1, 0.0, 4.0, 0.07, 0.0, 1.00},
    }};
    std::vector<Town> towns;
    for (const auto& s : seeds) {
        const double x = s.fx * cfg.width;
        const double y = s.river >= 0 ? river_y(static_cast<std::uint32_t>(s.river), x) + s.offset
                                      : 0.5 * (kRiverShapes[0].base + kRiverShapes[1].base);
        towns.push_back({s.name, clamp_coord(x, cfg.width), clamp_coord(y, cfg.height), s.radius,
                         s.weight, s.defence, s.value});
    }
    return towns;
}

Grid make_grid(const RegionConfig& cfg, const std::vector<Town>& towns) {
    Grid g;
    g.width = cfg.width;
    g.height = cfg.height;
    const std::uint32_t n = g.cell_count();
    g.ground_above_water_m.assign(n, 0.0F);
    g.reach.assign(n, Grid::kNoReach);
    g.defence_rp.assign(n, 0.0F);
    g.coastal.assign(n, 0);

    for (std::uint32_t y = 0; y < g.height; ++y) {
        for (std::uint32_t x = 0; x < g.width; ++x) {
            const std::uint32_t c = g.cell(x, y);
            const double fx = static_cast<double>(x);
            double best = 1e9;
            std::uint32_t nearest = 0;
            for (std::uint32_t r = 0; r < kRivers; ++r) {
                const double d = std::fabs(static_cast<double>(y) - river_y(r, fx));
                if (d < best) {
                    best = d;
                    nearest = r;
                }
            }
            const double undulation = 1.2 * cell_noise(cfg.seed, c, 1);
            double ground = 0.4 + 0.9 * best + undulation;
            if (best < 9.0) {
                const std::uint32_t segment =
                    std::min(kReachesPerRiver - 1, x * kReachesPerRiver / g.width);
                g.reach[c] = static_cast<std::uint16_t>(nearest * kReachesPerRiver + segment);
            }
            if (x + kCoastWidth >= g.width) {
                g.coastal[c] = 1;
                const double from_sea = static_cast<double>(g.width - 1 - x);
                ground = std::min(ground, 0.6 + 0.55 * from_sea + 0.8 * cell_noise(cfg.seed, c, 2));
            }
            g.ground_above_water_m[c] = static_cast<float>(ground);
        }
    }
    for (const auto& t : towns) {
        if (t.defence_rp <= 0.0) continue;
        for (std::uint32_t y = 0; y < g.height; ++y) {
            for (std::uint32_t x = 0; x < g.width; ++x) {
                const double dx = static_cast<double>(x) - t.x;
                const double dy = static_cast<double>(y) - t.y;
                if (std::sqrt(dx * dx + dy * dy) <= t.radius_cells) {
                    g.defence_rp[g.cell(x, y)] = static_cast<float>(t.defence_rp);
                }
            }
        }
    }
    return g;
}

Location make_location(Rng& rng, std::uint32_t id, std::uint32_t cell, double value_factor) {
    Location loc;
    loc.id = id;
    loc.cell = cell;
    const bool commercial = rng.uniform() < 0.09;
    loc.occupancy = commercial ? Occupancy::Commercial : Occupancy::Residential;
    const double u = rng.uniform();
    if (commercial) {
        loc.construction = u < 0.5    ? Construction::Steel
                           : u < 0.85 ? Construction::Masonry
                                      : Construction::Modern;
        loc.buildings_si = 1.1e6 * value_factor * std::exp(0.8 * sample_normal(rng));
        loc.contents_si = loc.buildings_si * (0.4 + 0.4 * rng.uniform());
        loc.floor_height_m = 0.10 + 0.20 * rng.uniform();
        loc.deductible = rng.uniform() < 0.6 ? 5'000.0 : 10'000.0;
    } else {
        loc.construction = u < 0.62   ? Construction::Masonry
                           : u < 0.90 ? Construction::Modern
                                      : Construction::Timber;
        loc.buildings_si = 285'000.0 * value_factor * std::exp(0.45 * sample_normal(rng));
        loc.contents_si = loc.buildings_si * (0.22 + 0.2 * rng.uniform());
        loc.floor_height_m = loc.construction == Construction::Modern ? 0.30 + 0.30 * rng.uniform()
                                                                      : 0.12 + 0.25 * rng.uniform();
        const double d = rng.uniform();
        loc.deductible = d < 0.6 ? 250.0 : d < 0.85 ? 500.0 : 1'000.0;
    }
    loc.buildings_si = std::round(loc.buildings_si / 1000.0) * 1000.0;
    loc.contents_si = std::round(loc.contents_si / 1000.0) * 1000.0;
    loc.floor_height_m = std::round(loc.floor_height_m * 100.0) / 100.0;
    loc.limit = loc.buildings_si + loc.contents_si;
    return loc;
}

Portfolio make_portfolio(const RegionConfig& cfg, const Grid& grid,
                         const std::vector<Town>& towns) {
    Rng rng(splitmix64(cfg.seed ^ 0xB00CULL));
    std::vector<double> weights;
    for (const auto& t : towns) weights.push_back(t.weight);
    const AliasTable pick(weights);
    Portfolio p;
    p.locations.reserve(cfg.locations);
    for (std::uint32_t i = 0; i < cfg.locations; ++i) {
        std::uint32_t cell = 0;
        double value = 1.0;
        if (rng.uniform() < 0.07) {  // farms, villages, the odd isolated pub
            cell = static_cast<std::uint32_t>(rng.below(grid.cell_count()));
        } else {
            const Town& t = towns[pick.sample(rng)];
            const double sd = t.radius_cells / 2.0;
            const auto x = clamp_coord(t.x + sd * sample_normal(rng), grid.width);
            const auto y = clamp_coord(t.y + sd * sample_normal(rng), grid.height);
            cell = grid.cell(x, y);
            value = t.value_factor;
        }
        p.locations.push_back(make_location(rng, i, cell, value));
    }
    return p;
}

void add_river_events(const RegionConfig& cfg, const Grid& grid, EventCatalogue& cat) {
    const std::uint32_t reaches = kRivers * kReachesPerRiver;
    std::vector<std::vector<std::uint32_t>> cells_by_reach(reaches);
    for (std::uint32_t c = 0; c < grid.cell_count(); ++c) {
        if (grid.reach[c] != Grid::kNoReach) cells_by_reach[grid.reach[c]].push_back(c);
    }
    std::vector<FootprintCell> fp;
    for (std::uint32_t r = 0; r < reaches; ++r) {
        Rng rng = Rng::for_stream(cfg.seed, 0x1000U + r);
        const auto rps = sorted_return_periods(rng, cfg.river_events_per_reach, 2.0, 2000.0);
        const auto rates = rates_from_return_periods(rps);
        const bool has_downstream = (r % kReachesPerRiver) + 1 < kReachesPerRiver;
        for (std::size_t i = 0; i < rps.size(); ++i) {
            fp.clear();
            // Each event has its own spatial pattern: one bank or reach end runs higher.
            const double tilt = 0.25 * (rng.uniform() - 0.5);
            auto flood = [&](std::uint32_t reach, double t) {
                for (const std::uint32_t c : cells_by_reach[reach]) {
                    const double depth = cell_depth_m(grid, c, Peril::River, t) +
                                         tilt * (cell_noise(cfg.seed ^ i, c, 7) - 0.5) * 2.0;
                    if (depth > 0.02) fp.push_back({c, static_cast<float>(depth)});
                }
            };
            flood(r, rps[i]);
            // Big floods carry downstream, attenuated: one event, two reaches.
            if (has_downstream && rps[i] > 25.0) flood(r + 1, rps[i] * 0.4);
            cat.add({0, Peril::River, static_cast<std::uint16_t>(r), rps[i], rates[i], 0, 0}, fp);
        }
    }
}

void add_surface_events(const RegionConfig& cfg, const Grid& grid, const std::vector<Town>& towns,
                        EventCatalogue& cat) {
    std::vector<FootprintCell> fp;
    for (std::uint32_t ti = 0; ti < towns.size(); ++ti) {
        const Town& t = towns[ti];
        Rng rng = Rng::for_stream(cfg.seed, 0x2000U + ti);
        const auto rps = sorted_return_periods(rng, cfg.surface_events_per_town, 5.0, 1000.0);
        const auto rates = rates_from_return_periods(rps);
        for (std::size_t i = 0; i < rps.size(); ++i) {
            fp.clear();
            const double level = water_level_m(Peril::SurfaceWater, rps[i]);
            if (level <= 0.0) {
                cat.add({0, Peril::SurfaceWater, static_cast<std::uint16_t>(ti), rps[i], rates[i],
                         0, 0},
                        fp);
                continue;
            }
            const double share = 0.02 + 0.10 * std::log(rps[i]) / std::log(1000.0);
            const auto r = static_cast<std::int64_t>(std::ceil(t.radius_cells));
            for (std::int64_t dy = -r; dy <= r; ++dy) {
                for (std::int64_t dx = -r; dx <= r; ++dx) {
                    const std::int64_t x = static_cast<std::int64_t>(t.x) + dx;
                    const std::int64_t y = static_cast<std::int64_t>(t.y) + dy;
                    if (x < 0 || y < 0 || x >= grid.width || y >= grid.height) continue;
                    if (static_cast<double>(dx * dx + dy * dy) > t.radius_cells * t.radius_cells)
                        continue;
                    const std::uint32_t c =
                        grid.cell(static_cast<std::uint32_t>(x), static_cast<std::uint32_t>(y));
                    const double low = grid.ground_above_water_m[c] < 2.0 ? 1.6 : 1.0;
                    if (rng.uniform() > share * low) continue;
                    const double depth = level * (0.5 + rng.uniform());
                    fp.push_back({c, static_cast<float>(depth)});
                }
            }
            cat.add(
                {0, Peril::SurfaceWater, static_cast<std::uint16_t>(ti), rps[i], rates[i], 0, 0},
                fp);
        }
    }
}

void add_coastal_events(const RegionConfig& cfg, const Grid& grid, EventCatalogue& cat) {
    std::vector<FootprintCell> fp;
    for (std::uint32_t s = 0; s < kCoastSegments; ++s) {
        Rng rng = Rng::for_stream(cfg.seed, 0x3000U + s);
        const auto rps = sorted_return_periods(rng, cfg.coastal_events_per_segment, 5.0, 5000.0);
        const auto rates = rates_from_return_periods(rps);
        const std::uint32_t y0 = s * grid.height / kCoastSegments;
        const std::uint32_t y1 = (s + 1) * grid.height / kCoastSegments;
        for (std::size_t i = 0; i < rps.size(); ++i) {
            fp.clear();
            for (std::uint32_t y = y0; y < y1; ++y) {
                for (std::uint32_t x = grid.width - kCoastWidth; x < grid.width; ++x) {
                    const std::uint32_t c = grid.cell(x, y);
                    const double depth = cell_depth_m(grid, c, Peril::Coastal, rps[i]);
                    if (depth > 0.02) fp.push_back({c, static_cast<float>(depth)});
                }
            }
            cat.add({0, Peril::Coastal, static_cast<std::uint16_t>(s), rps[i], rates[i], 0, 0}, fp);
        }
    }
}

}  // namespace

Region generate_hazard(const RegionConfig& config) {
    Region region;
    region.towns = make_towns(config);
    region.grid = make_grid(config, region.towns);
    add_river_events(config, region.grid, region.catalogue);
    add_surface_events(config, region.grid, region.towns, region.catalogue);
    add_coastal_events(config, region.grid, region.catalogue);
    return region;
}

Region generate_region(const RegionConfig& config) {
    Region region = generate_hazard(config);
    region.portfolio = make_portfolio(config, region.grid, region.towns);
    return region;
}

}  // namespace cat
