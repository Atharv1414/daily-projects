// Property-style tests on the generated GB network: three independent implementations
// (CSA, RAPTOR, reference oracle) must agree on hundreds of random queries.
#include <gtest/gtest.h>

#include <random>

#include "rjp/csa.hpp"
#include "rjp/generator.hpp"
#include "rjp/profile.hpp"
#include "rjp/raptor.hpp"
#include "rjp/reference.hpp"

using namespace rjp;

namespace {

const Network& gb() {
    static const Network net = generate_network();
    return net;
}

std::vector<Query> random_queries(const Network& net, std::size_t n, std::uint64_t seed) {
    std::mt19937_64 rng(seed);
    std::vector<Query> out;
    while (out.size() < n) {
        const auto a = static_cast<StationId>(rng() % net.station_count());
        const auto b = static_cast<StationId>(rng() % net.station_count());
        const Time t =
            hms(5, 0) + static_cast<Time>(rng() % static_cast<std::uint64_t>(hms(19, 0)));
        out.push_back(Query{a, b, t, 8});
    }
    return out;
}

}  // namespace

TEST(Differential, GeneratedNetworkIsRealisticallySized) {
    const auto& net = gb();
    EXPECT_GE(net.station_count(), 70U);
    EXPECT_GT(net.trip_count(), 1000U);
    EXPECT_GT(net.connections().size(), 5000U);
    EXPECT_GE(net.footpaths().size(), 16U);
}

TEST(Differential, CsaMatchesReferenceOracle) {
    const auto& net = gb();
    ConnectionScan csa(net);
    int reachable = 0;
    for (const auto& q : random_queries(net, 150, 1)) {
        const auto ref = reference_arrivals(net, q);
        const auto j = csa.earliest_arrival(q);
        if (ref.back() >= kUnreachable) {
            EXPECT_FALSE(j.has_value());
            continue;
        }
        ++reachable;
        ASSERT_TRUE(j.has_value());
        EXPECT_EQ(j->arrival(), ref.back())
            << net.station(q.from).code << "->" << net.station(q.to).code << " at "
            << format_time(q.depart);
        EXPECT_EQ(check_journey(net, q, *j), "");
    }
    EXPECT_GT(reachable, 100);  // most random pairs are connected in the daytime
}

TEST(Differential, RaptorParetoSetMatchesReferenceRoundByRound) {
    const auto& net = gb();
    Raptor raptor(net);
    for (const auto& q : random_queries(net, 150, 2)) {
        const auto ref = reference_arrivals(net, q);
        // Expected Pareto front: rounds where the oracle strictly improves.
        std::vector<std::pair<int, Time>> expected;
        Time best = kUnreachable;
        for (std::size_t k = 0; k < ref.size(); ++k) {
            if (ref[k] < best) {
                best = ref[k];
                expected.emplace_back(static_cast<int>(k), ref[k]);
            }
        }
        const auto got = raptor.pareto(q);
        ASSERT_EQ(got.size(), expected.size())
            << net.station(q.from).code << "->" << net.station(q.to).code;
        for (std::size_t i = 0; i < got.size(); ++i) {
            EXPECT_EQ(got[i].arrival(), expected[i].second);
            EXPECT_LE(got[i].trains(), expected[i].first);
            EXPECT_EQ(check_journey(net, q, got[i]), "");
        }
    }
}

TEST(Differential, ProfileIsNonDominatedAndConsistentWithCsa) {
    const auto& net = gb();
    ConnectionScan csa(net);
    const StationId from = *net.find_station("KGX");
    const StationId to = *net.find_station("EDB");
    const auto board = profile_search(net, from, to, hms(7, 0), hms(12, 0));
    ASSERT_GE(board.size(), 5U);
    for (std::size_t i = 0; i < board.size(); ++i) {
        if (i > 0) {
            EXPECT_GT(board[i].departure(), board[i - 1].departure());
            EXPECT_GT(board[i].arrival(), board[i - 1].arrival());  // otherwise dominated
        }
        const auto fresh = csa.earliest_arrival(Query{from, to, board[i].departure(), 8});
        ASSERT_TRUE(fresh.has_value());
        EXPECT_EQ(fresh->arrival(), board[i].arrival());
    }
}

TEST(Differential, GeneratorIsDeterministicPerSeed) {
    GeneratorConfig a;
    GeneratorConfig b;
    b.seed = 7;
    const auto n1 = generate_network(a);
    const auto n2 = generate_network(a);
    const auto n3 = generate_network(b);
    ASSERT_EQ(n1.connections().size(), n2.connections().size());
    bool all_same = true;
    bool any_diff = false;
    for (std::size_t i = 0; i < n1.connections().size(); ++i) {
        all_same &= n1.connections()[i].arrival == n2.connections()[i].arrival;
        any_diff |= n1.connections()[i].arrival != n3.connections()[i].arrival;
    }
    EXPECT_TRUE(all_same);
    EXPECT_TRUE(any_diff);
}

TEST(Differential, DensityScalesTheTimetable) {
    GeneratorConfig dense;
    dense.density = 2.0;
    EXPECT_GT(generate_network(dense).trip_count(), gb().trip_count() * 17 / 10);
    GeneratorConfig bad;
    bad.density = 0.0;
    EXPECT_THROW((void)generate_network(bad), std::invalid_argument);
}
