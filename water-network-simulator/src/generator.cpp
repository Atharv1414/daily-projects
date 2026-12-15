#include "hyd/generator.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <functional>
#include <limits>
#include <numbers>
#include <numeric>
#include <queue>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include "hyd/rng.hpp"

namespace hyd {

namespace {

constexpr double kLitresPerSecond = 1e-3;
constexpr double kDemandPerProperty = 0.34 / 86400.0;  // m3/s: 340 litres a day
constexpr double kPeakFactor = 2.1;
constexpr double kSizingVelocity = 0.75;
constexpr double kStreet = 85.0;  // metres between junctions
constexpr std::array kStockDiameters{0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6};

const std::vector<double> kDomestic{0.35, 0.30, 0.28, 0.28, 0.35, 0.70, 1.45, 1.95,
                                    1.75, 1.35, 1.15, 1.05, 1.05, 1.00, 0.95, 1.00,
                                    1.20, 1.50, 1.65, 1.50, 1.25, 0.95, 0.60, 0.36};
const std::vector<double> kFactory{0.40, 0.40, 0.40, 0.40, 0.40, 0.80, 1.50, 1.60,
                                   1.60, 1.60, 1.60, 1.50, 1.40, 1.60, 1.60, 1.60,
                                   1.50, 1.20, 0.60, 0.40, 0.40, 0.40, 0.40, 0.40};

std::string numbered(const std::string& prefix, std::size_t number) {
    std::array<char, 16> digits{};
    std::snprintf(digits.data(), digits.size(), "%04zu", number);
    return prefix + digits.data();
}

double stock_diameter(double flow) {
    const double needed = std::sqrt(4.0 * flow / (std::numbers::pi * kSizingVelocity));
    const auto fit = std::ranges::find_if(kStockDiameters, [&](double d) { return d >= needed; });
    return fit == kStockDiameters.end() ? kStockDiameters.back() : *fit;
}

/// Ground level: a valley running east, with a moor rising in the north-east corner. `width` and
/// `height` are the size of one district, so small test towns get the same shape.
double terrain(double x, double y, double width, double height) {
    const double valley = 92.0 + 0.011 * y + 7.0 * std::sin(x / 900.0) * std::cos(y / 700.0);
    const double dx = (x - 2.97 * width) / (0.62 * width);
    const double dy = (y - 1.96 * height) / (0.59 * height);
    return valley + 46.0 * std::exp(-(dx * dx + dy * dy));
}

struct StreetGrid {
    std::vector<std::size_t> nodes;
    std::vector<std::size_t> links;
};

/// Streets: a random spanning tree (so everyone is connected) plus some of the other blocks,
/// which leaves realistic loops and dead ends.
StreetGrid lay_streets(Network& net, Rng& rng, const std::string& prefix, double left,
                       double bottom, std::size_t columns, std::size_t rows,
                       double loop_probability,
                       const std::function<double(double, double)>& ground) {
    StreetGrid grid;
    for (std::size_t r = 0; r < rows; ++r) {
        for (std::size_t c = 0; c < columns; ++c) {
            const double x = left + kStreet * (static_cast<double>(c) + rng.uniform(-0.2, 0.2));
            const double y = bottom + kStreet * (static_cast<double>(r) + rng.uniform(-0.2, 0.2));
            const int customers = rng.chance(0.12) ? 0 : static_cast<int>(4 + rng.below(20));
            grid.nodes.push_back(net.add_node({.id = numbered(prefix, grid.nodes.size() + 1),
                                               .elevation = std::round(ground(x, y) * 100) / 100,
                                               .base_demand = customers * kDemandPerProperty,
                                               .pattern = 0,
                                               .customers = customers,
                                               .x = std::round(x),
                                               .y = std::round(y)}));
        }
    }
    std::vector<std::pair<std::size_t, std::size_t>> blocks;
    for (std::size_t r = 0; r < rows; ++r) {
        for (std::size_t c = 0; c < columns; ++c) {
            const auto here = r * columns + c;
            if (c + 1 < columns) blocks.emplace_back(here, here + 1);
            if (r + 1 < rows) blocks.emplace_back(here, here + columns);
        }
    }
    for (std::size_t i = blocks.size(); i > 1; --i) std::swap(blocks[i - 1], blocks[rng.below(i)]);
    std::vector<std::size_t> group(grid.nodes.size());
    std::iota(group.begin(), group.end(), std::size_t{0});
    const auto root = [&](std::size_t v) {
        while (group[v] != v) v = group[v] = group[group[v]];
        return v;
    };
    for (const auto& [a, b] : blocks) {
        const bool needed = root(a) != root(b);
        if (!needed && !rng.chance(loop_probability)) continue;
        group[root(a)] = root(b);
        const auto& from = net.nodes[grid.nodes[a]];
        const auto& to = net.nodes[grid.nodes[b]];
        const double length = std::round(std::hypot(from.x - to.x, from.y - to.y) * 10) / 10;
        grid.links.push_back(net.add_link({.id = numbered(prefix + "P", grid.links.size() + 1),
                                           .from = grid.nodes[a],
                                           .to = grid.nodes[b],
                                           .length = length,
                                           .diameter = kStockDiameters.front(),
                                           .roughness = std::round(rng.uniform(85.0, 140.0))}));
    }
    return grid;
}

/// Sizes pipes as a designer would: route each junction's peak demand along the shortest path from
/// the inlet, then pick the stock diameter that keeps velocity reasonable.
void size_pipes(Network& net, const StreetGrid& grid, std::size_t inlet) {
    std::vector<std::vector<std::size_t>> links_at(net.nodes.size());
    for (const auto l : grid.links) {
        links_at[net.links[l].from].push_back(l);
        links_at[net.links[l].to].push_back(l);
    }
    std::vector<double> distance(net.nodes.size(), std::numeric_limits<double>::infinity());
    std::vector<std::size_t> via(net.nodes.size(), kNone);
    std::vector<std::size_t> settled;
    using Entry = std::pair<double, std::size_t>;
    std::priority_queue<Entry, std::vector<Entry>, std::greater<>> queue;
    distance[inlet] = 0.0;
    queue.emplace(0.0, inlet);
    while (!queue.empty()) {
        const auto [d, n] = queue.top();
        queue.pop();
        if (d > distance[n]) continue;
        settled.push_back(n);
        for (const auto l : links_at[n]) {
            const auto m = net.links[l].other(n);
            if (d + net.links[l].length < distance[m]) {
                distance[m] = d + net.links[l].length;
                via[m] = l;
                queue.emplace(distance[m], m);
            }
        }
    }
    std::vector<double> carried(net.nodes.size(), 0.0);
    for (auto it = settled.rbegin(); it != settled.rend(); ++it) {
        const auto n = *it;
        carried[n] += net.nodes[n].base_demand * kPeakFactor;
        if (via[n] == kNone) continue;
        net.links[via[n]].diameter = stock_diameter(carried[n]);
        carried[net.links[via[n]].other(n)] += carried[n];
    }
}

void add_leakage(Network& net) {
    // About 0.11 L/s per km of main at 40 m, close to the average across English networks, shared
    // between the two ends of each pipe.
    constexpr double per_metre = 0.11 * kLitresPerSecond / 1000.0 / 6.3246;
    for (const auto& link : net.links) {
        if (!link.is_pipe()) continue;
        for (const auto n : {link.from, link.to}) {
            if (!net.nodes[n].fixed_head()) net.nodes[n].emitter += link.length / 2.0 * per_metre;
        }
    }
}

}  // namespace

Network make_town(const TownOptions& options) {
    Rng rng(options.seed);
    Network net;
    net.title = "Thornby supply zone (invented)";
    net.patterns = {kDomestic, kFactory};

    const double width = kStreet * static_cast<double>(options.columns + 1);
    const double height = kStreet * static_cast<double>(options.rows + 1);
    const auto ground = [&](double x, double y) { return terrain(x, y, width, height); };
    const auto works = net.add_node(
        {.id = "WORKS", .type = NodeType::Reservoir, .elevation = 158.0, .x = -900.0, .y = height});
    std::size_t trunk_pipes = 0;
    const auto lay_main = [&](std::size_t a, std::size_t b, double diameter) {
        const auto& from = net.nodes[a];
        const auto& to = net.nodes[b];
        return net.add_link({.id = numbered("TM", ++trunk_pipes),
                             .from = a,
                             .to = b,
                             .length = std::round(std::hypot(from.x - to.x, from.y - to.y)),
                             .diameter = diameter,
                             .roughness = 125.0});
    };
    const auto junction = [&](const std::string& id, double x, double y) {
        return net.add_node(
            {.id = id, .elevation = std::round(ground(x, y) * 100) / 100, .x = x, .y = y});
    };

    // Trunk: two mains leave the works, one between the rows of districts and one to the south,
    // joined at the far end so that either can carry the town.
    std::array<std::size_t, 3> centre{};
    std::array<std::size_t, 3> south{};
    for (std::size_t c = 0; c < 3; ++c) {
        const double x = std::round((static_cast<double>(c) + 0.5) * width);
        centre[c] = junction(numbered("TC", c + 1), x, std::round(height - 40.0));
        south[c] = junction(numbered("TS", c + 1), x, -150.0);
    }
    lay_main(works, centre[0], 0.5);
    lay_main(centre[0], centre[1], 0.4);
    lay_main(centre[1], centre[2], 0.4);
    lay_main(works, south[0], 0.4);
    lay_main(south[0], south[1], 0.4);
    lay_main(south[1], south[2], 0.3);
    lay_main(south[2], centre[2], 0.3);

    std::vector<StreetGrid> districts;
    for (std::size_t d = 0; d < 6; ++d) {
        const std::size_t column = d % 3;
        const bool north = d >= 3;
        const double left = static_cast<double>(column) * width + kStreet;
        const double bottom = (north ? height : 0.0) + kStreet / 2.0;
        const std::string prefix(1, static_cast<char>('A' + d));
        auto grid = lay_streets(net, rng, prefix, left, bottom, options.columns, options.rows, 0.45,
                                ground);

        // Southern districts are fed from the south main, northern ones from the centre main.
        const auto feed = north ? centre[column] : south[column];
        const auto inlet = grid.nodes[options.columns / 2];
        if (d == 1) {
            auto& works_unit = net.nodes[grid.nodes[grid.nodes.size() / 2 + 3]];
            works_unit.base_demand = 6.0 * kLitresPerSecond;
            works_unit.pattern = 1;
            works_unit.customers = 1;
        }
        size_pipes(net, grid, inlet);
        double highest = 0.0;
        double demand = 0.0;
        for (const auto n : grid.nodes) {
            highest = std::max(highest, net.nodes[n].elevation);
            demand += net.nodes[n].base_demand;
        }
        const double inlet_diameter = std::max(0.2, stock_diameter(demand * kPeakFactor));
        const auto& gate = net.nodes[inlet];
        if (d < 5) {
            const auto chamber = junction(prefix + "IN", gate.x, gate.y - 30.0);
            lay_main(feed, chamber, inlet_diameter);
            std::ignore =
                net.add_link({.id = prefix + "PRV",
                              .type = LinkType::PressureReducingValve,
                              .from = chamber,
                              .to = inlet,
                              .diameter = inlet_diameter,
                              .minor_loss = 2.0,
                              .setting = std::round(highest + 26.0 - net.nodes[inlet].elevation)});
        } else {
            const auto suction = junction("PSTN", net.nodes[feed].x + 40.0, net.nodes[feed].y);
            const auto delivery = junction("PDEL", net.nodes[feed].x + 60.0, net.nodes[feed].y);
            lay_main(feed, suction, 0.3);
            const double lift = highest + 24.0 + 4.0 - 150.0;
            const auto pump =
                net.add_link({.id = "PUMP1",
                              .type = LinkType::Pump,
                              .from = suction,
                              .to = delivery,
                              .curve = PumpCurve::from_design_point(demand * 2.6, lift)});
            const auto tank = net.add_node({.id = "HIGHMOOR",
                                            .type = NodeType::Tank,
                                            .elevation = std::round(highest + 24.0),
                                            .init_level = 3.0,
                                            .min_level = 0.5,
                                            .max_level = 4.5,
                                            .diameter = 14.0,
                                            .x = gate.x + 700.0,
                                            .y = gate.y + 500.0});
            lay_main(delivery, tank, 0.25);
            lay_main(tank, inlet, inlet_diameter);
            net.controls.push_back({pump, LinkStatus::Open, tank, false, 2.0});
            net.controls.push_back({pump, LinkStatus::Closed, tank, true, 4.0});
        }
        districts.push_back(std::move(grid));
    }

    // Shut boundary valves between neighbouring districts, there for emergencies.
    const auto boundary = [&](std::size_t a, std::size_t b, std::size_t offset_a,
                              std::size_t offset_b) {
        const auto l = lay_main(districts[a].nodes[offset_a], districts[b].nodes[offset_b], 0.15);
        net.links[l].status = LinkStatus::Closed;
    };
    const auto middle_row = options.rows / 2 * options.columns;
    boundary(0, 1, middle_row + options.columns - 1, middle_row);
    boundary(1, 2, middle_row + options.columns - 1, middle_row);
    boundary(3, 4, middle_row + options.columns - 1, middle_row);

    add_leakage(net);
    for (std::size_t l = 0; l < net.links.size(); ++l) {
        const auto& link = net.links[l];
        if (!link.is_pipe()) continue;
        // Trunk mains and boundary pipes are always valved.
        const double p = link.id.starts_with("TM") ? 1.0 : options.valve_probability;
        for (const auto n : {link.from, link.to}) {
            if (rng.chance(p)) net.valves.push_back({l, n});
        }
    }
    return net;
}

Network make_grid(std::size_t columns, std::size_t rows, std::uint64_t seed) {
    Rng rng(seed);
    Network net;
    net.title = "Benchmark grid";
    auto grid = lay_streets(net, rng, "N", 0.0, 0.0, columns, rows, 0.6, [](double x, double y) {
        return 20.0 + 6.0 * std::sin(x / 700.0) * std::cos(y / 900.0);
    });
    const auto source =
        net.add_node({.id = "SOURCE", .type = NodeType::Reservoir, .elevation = 90.0, .x = -100.0});
    size_pipes(net, grid, grid.nodes.front());
    std::ignore = net.add_link({.id = "INLET",
                                .from = source,
                                .to = grid.nodes.front(),
                                .length = 100.0,
                                .diameter = 1.0,
                                .roughness = 130.0});
    net.patterns = {{1.0}};
    add_leakage(net);
    return net;
}

}  // namespace hyd
