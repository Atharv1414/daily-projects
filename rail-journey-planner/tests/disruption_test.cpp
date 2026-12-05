#include "rjp/disruption.hpp"

#include <gtest/gtest.h>

#include "helpers.hpp"
#include "rjp/csa.hpp"

using namespace rjp;
using rjp::fixtures::sid;

namespace {
Time arrive(const Network& net, const char* from, const char* to, Time at) {
    ConnectionScan csa(net);
    const auto j = csa.earliest_arrival(Query{sid(net, from), sid(net, to), at, 8});
    return j ? j->arrival() : kUnreachable;
}
}  // namespace

TEST(Disruption, CancellingATripReroutesAndLeavesBaseUntouched) {
    const auto base = rjp::fixtures::toy_network();
    const std::vector<Disruption> ds{CancelTrip{"T5"}};
    DisruptionReport report;
    const auto after = apply_disruptions(base, ds, &report);
    ASSERT_TRUE(after.ok());
    EXPECT_EQ(report.trips_cancelled, 1U);
    EXPECT_EQ(arrive(after.value(), "AAA", "DDD", hms(7, 50)), hms(9, 20));  // T1 + T3
    EXPECT_EQ(arrive(base, "AAA", "DDD", hms(7, 50)), hms(9, 15));           // unchanged
}

TEST(Disruption, DelayPropagatesWithRecoveryAndBreaksConnections) {
    const auto base = rjp::fixtures::toy_network();
    // T1 leaves Alpha 10 minutes late and recovers 2 minutes at each later call.
    const std::vector<Disruption> ds{DelayTrip{"T1", "AAA", minutes(10), minutes(2)}};
    const auto after = apply_disruptions(base, ds).value();
    const auto& t1 = after.trip(*after.find_trip("T1"));
    EXPECT_EQ(t1.stops[0].departure, hms(8, 10));
    EXPECT_EQ(t1.stops[1].arrival, hms(8, 40));
    EXPECT_EQ(t1.stops[1].departure, hms(8, 38) > hms(8, 40) ? hms(8, 38) : hms(8, 40));
    EXPECT_EQ(t1.stops[2].arrival, hms(9, 8));
    // 09:08 at Charlie misses T5 (09:05), so the direct T4 is now best.
    EXPECT_EQ(arrive(after, "AAA", "DDD", hms(7, 50)), hms(9, 30));
}

TEST(Disruption, ClosingAStationRemovesCallsFootpathsAndShortTrips) {
    const auto base = rjp::fixtures::toy_network();
    const std::vector<Disruption> ds{CloseStation{"DDD"}};
    DisruptionReport report;
    const auto after = apply_disruptions(base, ds, &report).value();
    EXPECT_EQ(report.calls_removed, 5U);
    EXPECT_EQ(report.trips_dropped_too_short, 5U);  // T2, T3, T4, T5, T6 only had 2 calls
    EXPECT_EQ(after.trip_count(), 1U);
    EXPECT_TRUE(after.footpaths().empty());
    EXPECT_EQ(arrive(after, "AAA", "EEE", hms(7, 50)), kUnreachable);
}

TEST(Disruption, UnknownIdsAreErrorsNotSilentNoOps) {
    const auto base = rjp::fixtures::toy_network();
    const std::vector<Disruption> a{CancelTrip{"NOPE"}};
    const std::vector<Disruption> b{DelayTrip{"T1", "DDD", minutes(5), 0}};
    const std::vector<Disruption> c{CloseStation{"ZZZ"}};
    EXPECT_FALSE(apply_disruptions(base, a).ok());
    const auto rb = apply_disruptions(base, b);
    ASSERT_FALSE(rb.ok());
    EXPECT_NE(rb.error().message.find("does not call at DDD"), std::string::npos);
    EXPECT_FALSE(apply_disruptions(base, c).ok());
}

TEST(Disruption, ParsesCommandLineSpecs) {
    const auto c = parse_disruption("cancel:1S07");
    ASSERT_TRUE(c.ok());
    EXPECT_EQ(std::get<CancelTrip>(c.value()).trip_id, "1S07");
    const auto d = parse_disruption("delay:1S07:YRK:25:3");
    ASSERT_TRUE(d.ok());
    EXPECT_EQ(std::get<DelayTrip>(d.value()).delay, minutes(25));
    EXPECT_EQ(std::get<DelayTrip>(d.value()).recovery_per_call, minutes(3));
    EXPECT_TRUE(parse_disruption("close:DON").ok());
    for (const char* bad : {"cancel", "delay:1S07:YRK", "delay:1S07:YRK:-5", "strike:all",
                            "close:", "delay:1S07:YRK:x"}) {
        EXPECT_FALSE(parse_disruption(bad).ok()) << bad;
    }
}
