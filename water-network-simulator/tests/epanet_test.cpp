// Compares whole 24-hour runs with answers saved from the EPANET 2.2 engine itself
// (tools/epanet_reference.py).
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <fstream>
#include <map>
#include <sstream>
#include <string>

#include "hyd/inp.hpp"
#include "hyd/simulation.hpp"

namespace hyd {
namespace {

struct Reference {
    std::map<int, std::map<std::string, double>> head, flow;  // by second, then id
};

Reference load_reference(const std::string& name) {
    std::ifstream file(std::string{HYD_TEST_DATA} + "/" + name);
    Reference reference;
    std::string line;
    std::getline(file, line);
    while (std::getline(file, line)) {
        std::istringstream fields(line);
        std::string seconds, kind, id, value;
        std::getline(fields, seconds, ',');
        std::getline(fields, kind, ',');
        std::getline(fields, id, ',');
        std::getline(fields, value, ',');
        auto& table = kind == "head" ? reference.head : reference.flow;
        table[std::stoi(seconds)][id] = std::stod(value);
    }
    return reference;
}

struct Difference {
    double head = 0.0;  // m
    double flow = 0.0;  // L/s
    int hours = 0;
};

Difference compare(const Network& net, const DayResult& day, const Reference& reference) {
    Difference worst;
    for (const auto& step : day.steps) {
        // Only whole hours: events between them land a second or two apart.
        const auto second = static_cast<int>(std::lround(step.time));
        if (second % 3600 != 0) continue;
        const auto heads = reference.head.find(second);
        if (heads == reference.head.end()) continue;
        ++worst.hours;
        for (std::size_t n = 0; n < net.nodes.size(); ++n) {
            worst.head = std::max(worst.head,
                                  std::abs(step.state.head[n] - heads->second.at(net.nodes[n].id)));
        }
        const auto& flows = reference.flow.at(second);
        for (std::size_t l = 0; l < net.links.size(); ++l) {
            worst.flow = std::max(
                worst.flow, std::abs(step.state.flow[l] * 1000.0 - flows.at(net.links[l].id)));
        }
    }
    return worst;
}

Network small_town() {
    auto result = read_inp_file(std::string{HYD_TEST_DATA} + "/small_town.inp");
    EXPECT_TRUE(result.ok());
    return std::move(result.network);
}

TEST(Epanet, NormalDayMatchesWithFixedDemands) {
    const auto net = small_town();
    HydraulicSolver solver(net, {.demand_model = DemandModel::Fixed});
    const auto worst = compare(net, simulate_day(solver), load_reference("normal_day.csv"));
    EXPECT_EQ(worst.hours, 24);
    EXPECT_LT(worst.head, 0.005);
    EXPECT_LT(worst.flow, 0.02);
    RecordProperty("worst_head_m", std::to_string(worst.head));
    std::printf("worst difference from EPANET: %.5f m, %.5f L/s\n", worst.head, worst.flow);
}

TEST(Epanet, BurstDayMatchesWithPressureDrivenDemands) {
    const auto net = small_town();
    HydraulicSolver solver(net);
    const Burst burst{.node = *net.find_node("D0018"), .coefficient = 0.025};
    const auto day = simulate_day(solver, burst);
    const auto worst = compare(net, day, load_reference("burst_day.csv"));
    EXPECT_EQ(worst.hours, 24);
    EXPECT_LT(worst.head, 0.01);
    EXPECT_LT(worst.flow, 0.03);
    EXPECT_GT(day.totals.low_pressure_property_hours, 0.0) << "the case should be a hard one";
    std::printf("worst difference from EPANET: %.5f m, %.5f L/s\n", worst.head, worst.flow);
}

}  // namespace
}  // namespace hyd
