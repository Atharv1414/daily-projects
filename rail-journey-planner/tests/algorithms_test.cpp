#include <gtest/gtest.h>

#include "helpers.hpp"
#include "rjp/csa.hpp"
#include "rjp/raptor.hpp"
#include "rjp/reference.hpp"

using namespace rjp;
using rjp::fixtures::sid;

class ToyNetwork : public ::testing::Test {
  protected:
    Network net = rjp::fixtures::toy_network();
    Query q(const char* from, const char* to, int h, int m, int max_trips = 8) {
        return Query{sid(net, from), sid(net, to), hms(h, m), max_trips};
    }
};

TEST_F(ToyNetwork, CsaFindsEarliestArrivalWithAChange) {
    ConnectionScan csa(net);
    const auto j = csa.earliest_arrival(q("AAA", "DDD", 7, 50));
    ASSERT_TRUE(j.has_value());
    EXPECT_EQ(j->arrival(), hms(9, 15));  // T1 to Charlie, change to T5
    ASSERT_EQ(j->legs.size(), 2U);
    EXPECT_EQ(net.trip(*j->legs[0].trip).id, "T1");
    EXPECT_EQ(net.trip(*j->legs[1].trip).id, "T5");
    EXPECT_EQ(check_journey(net, q("AAA", "DDD", 7, 50), *j), "");
}

TEST_F(ToyNetwork, RaptorReturnsParetoSetOverTrainsAndArrival) {
    Raptor raptor(net);
    const auto options = raptor.pareto(q("AAA", "DDD", 7, 50));
    ASSERT_EQ(options.size(), 2U);
    EXPECT_EQ(options[0].trains(), 1);
    EXPECT_EQ(options[0].arrival(), hms(9, 30));  // direct T4
    EXPECT_EQ(options[1].trains(), 2);
    EXPECT_EQ(options[1].arrival(), hms(9, 15));
    for (const auto& j : options) {
        EXPECT_EQ(check_journey(net, q("AAA", "DDD", 7, 50), j), "");
    }
}

TEST_F(ToyNetwork, MinimumChangeTimeRulesOutTightConnection) {
    // Arrive Bravo 08:30; T2 leaves 08:33 but Bravo needs 5 minutes, so T3 (08:40) it is.
    ConnectionScan csa(net);
    Raptor raptor(net);
    // No option may use T2: it leaves Bravo only 3 minutes after T1 arrives.
    auto query = q("AAA", "DDD", 7, 55);
    const auto with_raptor = raptor.pareto(query);
    for (const auto& j : with_raptor) {
        for (const auto& leg : j.legs) {
            if (leg.trip) {
                EXPECT_NE(net.trip(*leg.trip).id, "T2");
            }
        }
    }
    const auto via_bravo = csa.earliest_arrival(q("BBB", "DDD", 8, 31));
    ASSERT_TRUE(via_bravo.has_value());
    EXPECT_EQ(via_bravo->arrival(), hms(9, 10));  // starting at Bravo needs no change time
}

TEST_F(ToyNetwork, WalksToADestinationWithNoTrains) {
    ConnectionScan csa(net);
    const auto j = csa.earliest_arrival(q("AAA", "EEE", 7, 50));
    ASSERT_TRUE(j.has_value());
    EXPECT_EQ(j->arrival(), hms(9, 20));
    EXPECT_EQ(j->legs.back().kind, Leg::Kind::Walk);
    Raptor raptor(net);
    const auto options = raptor.pareto(q("AAA", "EEE", 7, 50));
    ASSERT_FALSE(options.empty());
    EXPECT_EQ(options.back().arrival(), hms(9, 20));
}

TEST_F(ToyNetwork, WalksFromTheOriginToCatchATrain) {
    Raptor raptor(net);
    ConnectionScan csa(net);
    const auto query = q("EEE", "AAA", 9, 0);
    const auto j = csa.earliest_arrival(query);
    ASSERT_TRUE(j.has_value());
    EXPECT_EQ(j->arrival(), hms(10, 30));
    EXPECT_EQ(j->legs.front().kind, Leg::Kind::Walk);
    EXPECT_EQ(check_journey(net, query, *j), "");
    const auto options = raptor.pareto(query);
    ASSERT_EQ(options.size(), 1U);
    EXPECT_EQ(check_journey(net, query, options[0]), "");
}

TEST_F(ToyNetwork, SameOriginAndDestinationIsAnEmptyJourney) {
    ConnectionScan csa(net);
    const auto j = csa.earliest_arrival(q("CCC", "CCC", 12, 0));
    ASSERT_TRUE(j.has_value());
    EXPECT_TRUE(j->legs.empty());
    EXPECT_EQ(j->arrival(), hms(12, 0));
}

TEST_F(ToyNetwork, NoJourneyAfterTheLastTrain) {
    ConnectionScan csa(net);
    Raptor raptor(net);
    EXPECT_FALSE(csa.earliest_arrival(q("AAA", "DDD", 9, 0)).has_value());
    EXPECT_TRUE(raptor.pareto(q("AAA", "DDD", 9, 0)).empty());
    EXPECT_FALSE(csa.earliest_arrival(q("CCC", "BBB", 6, 0)).has_value());  // never served
}

TEST_F(ToyNetwork, MaxTripsLimitsRounds) {
    Raptor raptor(net);
    const auto one = raptor.pareto(q("AAA", "DDD", 7, 50, 1));
    ASSERT_EQ(one.size(), 1U);
    EXPECT_EQ(one[0].arrival(), hms(9, 30));
    const auto ref = reference_arrivals(net, q("AAA", "DDD", 7, 50, 3));
    ASSERT_EQ(ref.size(), 4U);
    EXPECT_EQ(ref[0], kUnreachable);
    EXPECT_EQ(ref[1], hms(9, 30));
    EXPECT_EQ(ref[2], hms(9, 15));
    EXPECT_EQ(ref[3], hms(9, 15));
}

TEST_F(ToyNetwork, ReusingAnInstanceGivesIndependentAnswers) {
    ConnectionScan csa(net);
    const auto first = csa.earliest_arrival(q("AAA", "DDD", 7, 50));
    (void)csa.earliest_arrival(q("EEE", "AAA", 9, 0));
    const auto again = csa.earliest_arrival(q("AAA", "DDD", 7, 50));
    ASSERT_TRUE(first && again);
    EXPECT_EQ(first->arrival(), again->arrival());
    EXPECT_GT(csa.last_stats().connections_scanned, 0U);
}

TEST_F(ToyNetwork, JourneyCheckerCatchesBrokenJourneys) {
    ConnectionScan csa(net);
    const auto query = q("AAA", "DDD", 7, 50);
    auto j = *csa.earliest_arrival(query);
    j.legs[1].departure -= minutes(4);  // pretend T5 leaves earlier than timetabled
    EXPECT_NE(check_journey(net, query, j), "");
    auto k = *csa.earliest_arrival(query);
    k.legs.pop_back();
    EXPECT_EQ(check_journey(net, query, k), "journey does not end at the destination");
}
