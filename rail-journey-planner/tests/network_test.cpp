#include "rjp/network.hpp"

#include <gtest/gtest.h>

#include <algorithm>

#include "helpers.hpp"

using namespace rjp;

namespace {
StopTime at(StationId s, int h, int m) { return StopTime{s, hms(h, m), hms(h, m)}; }
std::vector<Station> three() { return {{"AAA", "A", 0}, {"BBB", "B", 0}, {"CCC", "C", 0}}; }
}  // namespace

TEST(Network, ConnectionsAreSortedByDeparture) {
    const auto net = fixtures::toy_network();
    const auto c = net.connections();
    EXPECT_EQ(c.size(), 7U);
    EXPECT_TRUE(std::is_sorted(c.begin(), c.end(), [](const Connection& a, const Connection& b) {
        return a.departure < b.departure;
    }));
    EXPECT_EQ(net.first_connection_at_or_after(hms(9, 0)), 5U);  // T5 09:05 is the 6th
}

TEST(Network, RejectsInvalidTimetablesWithAllReasons) {
    std::vector<Trip> trips{{"X1", "", {at(0, 9, 0), at(1, 8, 0)}},   // goes back in time
                            {"X1", "", {at(0, 9, 0), at(1, 9, 30)}},  // duplicate id
                            {"X2", "", {at(0, 9, 0)}}};               // too short
    const auto r = Network::build(three(), trips, {});
    ASSERT_FALSE(r.ok());
    EXPECT_NE(r.error().message.find("3 timetable error(s)"), std::string::npos);
    EXPECT_NE(r.error().message.find("non-increasing"), std::string::npos);
    EXPECT_NE(r.error().message.find("duplicate trip id X1"), std::string::npos);
}

TEST(Network, RejectsBadStationsAndFootpaths) {
    std::vector<Station> stations{{"AAA", "A", 0}, {"AAA", "dupe", 0}};
    const auto r = Network::build(stations, {}, {Footpath{0, 0, 60}, Footpath{0, 1, 0}});
    ASSERT_FALSE(r.ok());
    EXPECT_NE(r.error().message.find("duplicate station code AAA"), std::string::npos);
    EXPECT_NE(r.error().message.find("must take positive time"), std::string::npos);
}

TEST(Network, SplitsOvertakingTripsIntoSeparateRoutes) {
    // Same calling pattern, but the second train overtakes the first between A and C.
    std::vector<Trip> trips{{"SLOW", "", {at(0, 9, 0), at(1, 9, 40), at(2, 10, 30)}},
                            {"FAST", "", {at(0, 9, 10), at(1, 9, 30), at(2, 9, 50)}},
                            {"NEXT", "", {at(0, 10, 0), at(1, 10, 40), at(2, 11, 30)}}};
    const auto net = Network::build(three(), trips, {}).value();
    EXPECT_EQ(net.routes().size(), 2U);
    EXPECT_EQ(net.route_of(0), net.route_of(2));  // SLOW and NEXT keep order
    EXPECT_NE(net.route_of(0), net.route_of(1));
    for (const auto& route : net.routes()) {
        for (std::size_t i = 1; i < route.trips.size(); ++i) {
            for (std::size_t s = 0; s < route.stations.size(); ++s) {
                EXPECT_LE(net.trip(route.trips[i - 1]).stops[s].departure,
                          net.trip(route.trips[i]).stops[s].departure);
            }
        }
    }
}

TEST(Network, KeepsOnlyFastestDuplicateFootpath) {
    const auto net =
        Network::build(three(), {}, {Footpath{0, 1, 600}, Footpath{0, 1, 300}}).value();
    ASSERT_EQ(net.footpaths_from(0).size(), 1U);
    EXPECT_EQ(net.footpaths_from(0)[0].duration, 300);
    EXPECT_TRUE(net.footpaths_from(2).empty());
}

TEST(Network, LooksUpStationsAndTripsById) {
    const auto net = fixtures::toy_network();
    EXPECT_EQ(net.find_station("CCC"), 2U);
    EXPECT_FALSE(net.find_station("ZZZ").has_value());
    EXPECT_EQ(net.find_trip("T5"), 4U);
    EXPECT_EQ(net.routes_at(fixtures::sid(net, "BBB")).size(), 2U);  // T1; T2 + T3 share one
}
