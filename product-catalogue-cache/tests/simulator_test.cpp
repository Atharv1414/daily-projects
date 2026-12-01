#include "pcc/simulator.hpp"

#include <gtest/gtest.h>

#include <unordered_set>

#include "pcc/random.hpp"
#include "pcc/workload.hpp"

namespace {

pcc::TraceSpec small_spec(pcc::Workload workload) {
    pcc::TraceSpec spec;
    spec.workload = workload;
    spec.products = 5'000;
    spec.requests = 60'000;
    spec.seed = 9;
    return spec;
}

TEST(Workload, TracesAreDeterministic) {
    for (const auto workload : pcc::all_workloads()) {
        const auto a = pcc::generate_trace(small_spec(workload));
        const auto b = pcc::generate_trace(small_spec(workload));
        EXPECT_EQ(a, b) << pcc::to_string(workload);
        EXPECT_EQ(a.size(), 60'000U);
    }
}

TEST(Workload, CrawlerVisitsEveryProduct) {
    auto spec = small_spec(pcc::Workload::Crawler);
    spec.crawler_share = 0.5;
    const auto trace = pcc::generate_trace(spec);
    const std::unordered_set<pcc::Key> distinct(trace.begin(), trace.end());
    EXPECT_EQ(distinct.size(), spec.products);
}

TEST(Workload, ParseRoundTripsAndRejectsUnknown) {
    for (const auto workload : pcc::all_workloads()) {
        EXPECT_EQ(pcc::parse_workload(pcc::to_string(workload)), workload);
    }
    EXPECT_FALSE(pcc::parse_workload("black-friday"));
}

TEST(Simulator, OptimalIsAnUpperBoundForEveryPolicy) {
    for (const auto workload : pcc::all_workloads()) {
        const auto trace = pcc::generate_trace(small_spec(workload));
        const auto results = pcc::compare_policies(trace, 100);
        const double optimum = results.back().hit_ratio();
        for (std::size_t i = 0; i + 1 < results.size(); ++i) {
            EXPECT_LE(results[i].hit_ratio(), optimum + 1e-12)
                << results[i].policy << " on " << pcc::to_string(workload);
        }
    }
}

TEST(Simulator, OptimalMatchesHandWorkedExample) {
    // Capacity 2, trace a b c a b: MIN keeps a and b by bypassing c, giving 2 hits.
    const std::vector<pcc::Key> trace{1, 2, 3, 1, 2};
    EXPECT_EQ(pcc::simulate_optimal(trace, 2).hits, 2U);
    pcc::LruPolicy lru(2);
    EXPECT_EQ(pcc::simulate(lru, trace).hits, 0U);  // LRU thrashes
}

TEST(Simulator, WTinyLfuBeatsLruWhenACrawlerScans) {
    const auto trace = pcc::generate_trace(small_spec(pcc::Workload::Crawler));
    pcc::LruPolicy lru(100);
    pcc::WTinyLfuPolicy tiny(100);
    const double lru_ratio = pcc::simulate(lru, trace).hit_ratio();
    const double tiny_ratio = pcc::simulate(tiny, trace).hit_ratio();
    EXPECT_GT(tiny_ratio, lru_ratio * 1.2);
}

TEST(Simulator, HitsNeverExceedRequests) {
    const auto trace = pcc::generate_trace(small_spec(pcc::Workload::Browsing));
    for (const auto& result : pcc::compare_policies(trace, 50)) {
        EXPECT_LE(result.hits, result.requests);
        EXPECT_EQ(result.requests, trace.size());
    }
}

}  // namespace
