#include "rte/best_path.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <vector>

namespace rte {
namespace {

Route route(PeerId peer, std::vector<Asn> path, std::uint32_t local_pref = 100,
            std::uint32_t med = 0) {
    Route r;
    r.prefix = make_prefix(make_addr(81, 2, 0, 0), 16);
    r.peer = peer;
    r.router_id = make_addr(192, 0, 2, static_cast<unsigned>(peer));
    r.attrs.as_path = std::move(path);
    r.attrs.local_pref = local_pref;
    r.attrs.med = med;
    r.attrs.next_hop = make_addr(192, 0, 2, 100 + static_cast<unsigned>(peer));
    return r;
}

TEST(BestPath, HigherLocalPrefWinsOverShorterPath) {
    const std::vector routes = {route(1, {64497}, 100), route(2, {64505, 1, 2, 3}, 200)};
    const auto sel = select_best(routes);
    ASSERT_TRUE(sel);
    EXPECT_EQ(sel->index, 1U);
    EXPECT_EQ(sel->decided_by, DecisionStep::LocalPref);
}

struct StepCase {
    const char* name;
    Route a;
    Route b;
    DecisionStep expected;
};

class DecisionSteps : public ::testing::TestWithParam<StepCase> {};

TEST_P(DecisionSteps, FirstRouteWinsAtTheExpectedStep) {
    const auto& c = GetParam();
    const auto cmp = compare_routes(c.a, c.b, true);
    EXPECT_LT(cmp.order, 0) << c.name;
    EXPECT_EQ(cmp.step, c.expected) << c.name;
    // And the comparison is antisymmetric.
    EXPECT_GT(compare_routes(c.b, c.a, true).order, 0) << c.name;
}

Route with_origin(Route r, Origin o) {
    r.attrs.origin = o;
    return r;
}
Route ibgp(Route r) {
    r.peer_type = PeerType::Ibgp;
    return r;
}
Route igp(Route r, std::uint32_t cost) {
    r.igp_cost = cost;
    return r;
}

INSTANTIATE_TEST_SUITE_P(
    Rfc4271, DecisionSteps,
    ::testing::Values(
        StepCase{"local-pref", route(1, {1, 2}, 150), route(2, {1}, 100), DecisionStep::LocalPref},
        StepCase{"as-path", route(1, {1}), route(2, {1, 2}), DecisionStep::AsPathLength},
        StepCase{"origin", with_origin(route(1, {1}), Origin::Igp),
                 with_origin(route(2, {1}), Origin::Incomplete), DecisionStep::OriginCode},
        StepCase{"med", route(1, {1}, 100, 10), route(2, {1}, 100, 50), DecisionStep::Med},
        StepCase{"ebgp", route(2, {1}), ibgp(route(1, {1})), DecisionStep::EbgpOverIbgp},
        StepCase{"igp", igp(route(2, {1}), 5), igp(route(1, {1}), 10), DecisionStep::IgpCost},
        StepCase{"router-id", route(1, {1}), route(2, {1}), DecisionStep::RouterId}),
    [](const auto& test_case) {
        std::string n = test_case.param.name;
        std::replace(n.begin(), n.end(), '-', '_');
        return n;
    });

TEST(BestPath, MedIgnoredBetweenDifferentNeighbourAses) {
    // Same length paths via different neighbours: MED must not decide.
    const auto a = route(1, {64497, 9}, 100, 500);
    const auto b = route(2, {64498, 9}, 100, 0);
    EXPECT_EQ(compare_routes(a, b, false).step, DecisionStep::RouterId);
    const std::vector routes = {a, b};
    EXPECT_EQ(select_best(routes)->index, 0U);  // lower router id
}

TEST(BestPath, SuppressedRoutesAreNeverChosen) {
    std::vector routes = {route(1, {1}, 300), route(2, {1, 2}, 100)};
    routes[0].suppressed = true;
    const auto sel = select_best(routes);
    ASSERT_TRUE(sel);
    EXPECT_EQ(sel->index, 1U);
    EXPECT_EQ(sel->decided_by, DecisionStep::Identical);
    routes[1].suppressed = true;
    EXPECT_FALSE(select_best(routes));
}

// The classic MED non-transitivity example: A and B are from AS 1, C from AS 2.
// A beats B on MED, B beats C on router id, C beats A on IGP cost.
std::vector<Route> med_cycle() {
    auto a = igp(route(3, {1, 9}, 100, 50), 20);
    auto b = igp(route(1, {1, 9}, 100, 10), 30);
    auto c = igp(route(2, {2, 9}, 100, 0), 25);
    return {a, b, c};
}

TEST(BestPath, NaiveSelectionDependsOnArrivalOrder) {
    auto routes = med_cycle();
    std::vector<PeerId> winners;
    std::sort(routes.begin(), routes.end(), [](auto& x, auto& y) { return x.peer < y.peer; });
    do {
        winners.push_back(routes[*select_best_naive(routes)].peer);
    } while (std::next_permutation(routes.begin(), routes.end(),
                                   [](auto& x, auto& y) { return x.peer < y.peer; }));
    std::sort(winners.begin(), winners.end());
    winners.erase(std::unique(winners.begin(), winners.end()), winners.end());
    EXPECT_GT(winners.size(), 1U) << "the naive procedure should be order dependent here";
}

TEST(BestPath, DeterministicMedIsOrderIndependent) {
    auto routes = med_cycle();
    std::sort(routes.begin(), routes.end(), [](auto& x, auto& y) { return x.peer < y.peer; });
    std::vector<PeerId> winners;
    do {
        winners.push_back(routes[select_best(routes)->index].peer);
    } while (std::next_permutation(routes.begin(), routes.end(),
                                   [](auto& x, auto& y) { return x.peer < y.peer; }));
    EXPECT_TRUE(std::all_of(winners.begin(), winners.end(),
                            [&](PeerId p) { return p == winners.front(); }));
}

}  // namespace
}  // namespace rte
