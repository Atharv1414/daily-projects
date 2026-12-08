#include <gtest/gtest.h>

#include "test_util.hpp"
#include "vro/data.hpp"

using namespace vro;

TEST(Haversine, LondonToManchesterIsAbout262Km) {
    const double km = haversine_km({51.5074, -0.1278}, {53.4808, -2.2426});
    EXPECT_NEAR(km, 262.0, 2.0);
    EXPECT_DOUBLE_EQ(haversine_km({52.0, -1.0}, {52.0, -1.0}), 0.0);
}

TEST(Instance, ValidationReportsEveryProblemAtOnce) {
    Fleet fleet;
    Stop depot{"D", "depot", {52.0, -1.0}, 0, 0, 0, 0};
    std::vector<Stop> customers{
        {"A", "x", {52.1, -1.0}, 0, hours(9), hours(10), 60},    // no parcels
        {"A", "x", {52.1, -1.0}, 5, hours(11), hours(10), 60},   // duplicate id, bad window
        {"B", "x", {95.0, -1.0}, 500, hours(9), hours(10), -1},  // lat, capacity, service
        {"C", "x", {52.1, -1.0}, 5, hours(19), hours(20), 60},   // outside the shift
    };
    auto inst = Instance::create(depot, customers, fleet);
    ASSERT_FALSE(inst);
    const std::string& msg = inst.error().message;
    for (const char* expected :
         {"demand must be positive", "duplicate id A", "window opens after it closes",
          "coordinates out of range", "exceeds van capacity", "negative service time",
          "outside the shift"}) {
        EXPECT_NE(msg.find(expected), std::string::npos) << expected << " missing from: " << msg;
    }
}

TEST(Instance, RejectsBadFleetAndBadMatrices) {
    Fleet fleet;
    fleet.vans = 0;
    fleet.shift_end = fleet.shift_start;
    auto inst = Instance::create({"D", "d", {}, 0, 0, 0, 0}, {}, fleet);
    ASSERT_FALSE(inst);
    EXPECT_NE(inst.error().message.find("at least one van"), std::string::npos);
    EXPECT_NE(inst.error().message.find("shift must end"), std::string::npos);

    auto wrong = Instance::from_matrices({"D", "d", {}, 0, 0, 0, 0}, {}, Fleet{}, {0, 1}, {0});
    EXPECT_FALSE(wrong);
}

TEST(Instance, MatricesAreConsistentOnTheGeneratedDay) {
    const Instance inst = fixtures::generated(120);
    for (int i = 0; i < inst.nodes(); ++i) {
        EXPECT_EQ(inst.metres(i, i), 0);
        EXPECT_EQ(inst.arc(i, i), 0);
        for (int j = 0; j < inst.nodes(); ++j) {
            ASSERT_EQ(inst.metres(i, j), inst.metres(j, i));
            if (i != j && j != 0) {
                ASSERT_GE(inst.travel(i, j), 90);  // parking always applies
            }
        }
    }
    // Road distance follows the circuity factor (1.3 x straight line).
    const double straight = haversine_km(inst.stop(0).loc, inst.stop(1).loc);
    EXPECT_NEAR(static_cast<double>(inst.metres(0, 1)) / 1000.0, straight * 1.3, 0.01);
    EXPECT_GE(inst.min_vans_by_capacity(), 1);
}

TEST(Instance, NeighbourListsAreTheNearestCustomersInOrder) {
    const Instance inst = fixtures::generated(80);
    for (int i = 1; i < inst.nodes(); ++i) {
        const auto near = inst.neighbours(i);
        ASSERT_EQ(near.size(), 25U);
        for (std::size_t k = 0; k < near.size(); ++k) {
            ASSERT_NE(near[k], i);
            ASSERT_NE(near[k], 0);
            if (k > 0) {
                ASSERT_LE(inst.metres(i, near[k - 1]), inst.metres(i, near[k]));
            }
        }
        // Nothing outside the list is closer than the furthest neighbour.
        const auto furthest = inst.metres(i, near.back());
        int closer = 0;
        for (int j = 1; j < inst.nodes(); ++j) {
            if (j != i && inst.metres(i, j) < furthest) ++closer;
        }
        ASSERT_LE(closer, 24);
    }
}

TEST(Generator, IsDeterministicAndRealistic) {
    GeneratorConfig cfg;
    cfg.customers = 400;
    const DeliveryDay a = generate_day(cfg);
    const DeliveryDay b = generate_day(cfg);
    ASSERT_EQ(a.customers.size(), 400U);
    int business_hours = 0;
    int slots = 0;
    for (std::size_t i = 0; i < a.customers.size(); ++i) {
        const Stop& s = a.customers[i];
        ASSERT_EQ(s.id, b.customers[i].id);
        ASSERT_DOUBLE_EQ(s.loc.lat, b.customers[i].loc.lat);
        ASSERT_GE(s.demand, 1);
        ASSERT_LE(s.ready, s.due);
        ASSERT_GE(s.ready, cfg.fleet.shift_start);
        if (s.due == hours(17)) ++business_hours;
        if (s.due - s.ready == hours(1)) ++slots;
    }
    EXPECT_GT(business_hours, 40);  // ~28% businesses, ~80% of them open until 5pm
    EXPECT_GT(slots, 5);            // ~5% of homes pay for a one-hour slot
}
