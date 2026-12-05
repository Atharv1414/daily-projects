#include "rjp/planner.hpp"

#include <gtest/gtest.h>

#include <random>
#include <thread>

#include "rjp/disruption.hpp"
#include "rjp/generator.hpp"

using namespace rjp;

namespace {
std::vector<Query> queries(const Network& net, std::size_t n) {
    std::mt19937_64 rng(99);
    std::vector<Query> out;
    for (std::size_t i = 0; i < n; ++i) {
        out.push_back(Query{static_cast<StationId>(rng() % net.station_count()),
                            static_cast<StationId>(rng() % net.station_count()),
                            hms(6, 0) + static_cast<Time>(rng() % 36000), 8});
    }
    return out;
}
}  // namespace

class PlannerThreads : public ::testing::TestWithParam<unsigned> {};

TEST_P(PlannerThreads, BatchMatchesSequentialAnswers) {
    JourneyPlanner planner(generate_network());
    const auto qs = queries(*planner.snapshot(), 300);
    const auto batch = planner.plan_batch(qs, GetParam(), Algorithm::Raptor);
    ASSERT_EQ(batch.journeys.size(), qs.size());
    for (std::size_t i = 0; i < qs.size(); ++i) {
        const auto single = planner.plan(qs[i], Algorithm::Csa);
        ASSERT_EQ(single.has_value(), batch.journeys[i].has_value());
        if (single) {
            EXPECT_EQ(single->arrival(), batch.journeys[i]->arrival());
        }
    }
}
INSTANTIATE_TEST_SUITE_P(Planner, PlannerThreads, ::testing::Values(1U, 3U, 8U));

TEST(Planner, PublishSwapsSnapshotWhileOldOneStaysValid) {
    JourneyPlanner planner(generate_network());
    const auto old_snap = planner.snapshot();
    EXPECT_EQ(planner.version(), 1U);
    const auto& net = *old_snap;
    const std::vector<Disruption> ds{CloseStation{"YRK"}};
    const auto v = planner.publish(apply_disruptions(net, ds).value());
    EXPECT_EQ(v, 2U);
    EXPECT_TRUE(old_snap->find_station("YRK").has_value());
    const StationId yrk = *old_snap->find_station("YRK");
    const StationId kgx = *old_snap->find_station("KGX");
    EXPECT_TRUE(planner.plan(Query{kgx, *net.find_station("EDB"), hms(8, 0), 8}).has_value());
    EXPECT_FALSE(planner.plan(Query{kgx, yrk, hms(8, 0), 8}).has_value());  // closed now
}

TEST(Planner, ConcurrentPublishDoesNotDisturbRunningBatches) {
    JourneyPlanner planner(generate_network());
    const auto qs = queries(*planner.snapshot(), 400);
    std::jthread publisher([&](const std::stop_token& stop) {
        GeneratorConfig cfg;
        int n = 0;
        while (!stop.stop_requested() && n < 3) {
            cfg.seed = static_cast<std::uint64_t>(100 + n++);
            (void)planner.publish(generate_network(cfg));
        }
    });
    const auto r = planner.plan_batch(qs, 4);
    EXPECT_EQ(r.journeys.size(), qs.size());
    EXPECT_GE(r.snapshot_version, 1U);
}

TEST(Planner, OutOfRangeStationsGiveNoJourney) {
    JourneyPlanner planner(generate_network());
    const Query bad{9999, 0, hms(8, 0), 8};
    EXPECT_FALSE(planner.plan(bad).has_value());
    const std::vector<Query> qs{bad};
    EXPECT_FALSE(planner.plan_batch(qs, 2).journeys[0].has_value());
    EXPECT_TRUE(planner.plan_batch({}, 4).journeys.empty());
}
