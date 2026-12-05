// Benchmark: query latency of CSA, RAPTOR and the reference oracle, and batch throughput.
#include <chrono>
#include <cstdio>
#include <random>
#include <vector>

#include "rjp/csa.hpp"
#include "rjp/generator.hpp"
#include "rjp/planner.hpp"
#include "rjp/raptor.hpp"
#include "rjp/reference.hpp"

namespace {

using namespace rjp;
using Clock = std::chrono::steady_clock;

std::vector<Query> random_queries(const Network& net, std::size_t n, std::uint64_t seed) {
    std::mt19937_64 rng(seed);
    std::vector<Query> qs;
    while (qs.size() < n) {
        const auto from = static_cast<StationId>(rng() % net.station_count());
        const auto to = static_cast<StationId>(rng() % net.station_count());
        if (from == to) continue;
        const Time t =
            hms(6, 0) + static_cast<Time>(rng() % static_cast<std::uint64_t>(hms(12, 0)));
        qs.push_back(Query{from, to, t, 8});
    }
    return qs;
}

template <typename F>
double micros_per_query(const std::vector<Query>& qs, F&& f) {
    const auto t0 = Clock::now();
    std::size_t found = 0;
    for (const auto& q : qs) found += f(q) ? 1 : 0;
    const double us = std::chrono::duration<double, std::micro>(Clock::now() - t0).count();
    if (found == 0) std::puts("(no journeys found)");
    return us / static_cast<double>(qs.size());
}

void run(double density) {
    GeneratorConfig cfg;
    cfg.density = density;
    const Network net = generate_network(cfg);
    std::printf("\ndensity %.0fx: %zu trains, %zu connections, %zu routes\n", density,
                net.trip_count(), net.connections().size(), net.routes().size());
    const auto qs = random_queries(net, 2000, 7);
    ConnectionScan csa(net);
    Raptor raptor(net);
    const double csa_us =
        micros_per_query(qs, [&](const Query& q) { return csa.earliest_arrival(q).has_value(); });
    const double raptor_us =
        micros_per_query(qs, [&](const Query& q) { return !raptor.pareto(q).empty(); });
    const std::vector<Query> few(qs.begin(), qs.begin() + 100);
    const double ref_us = micros_per_query(
        few, [&](const Query& q) { return reference_arrivals(net, q).back() < kUnreachable; });
    std::printf("  %-34s %10.1f us/query\n", "CSA earliest arrival", csa_us);
    std::printf("  %-34s %10.1f us/query\n", "RAPTOR full Pareto set", raptor_us);
    std::printf("  %-34s %10.1f us/query\n", "reference oracle (no pruning)", ref_us);

    JourneyPlanner planner(generate_network(cfg));
    const auto many = random_queries(net, 20000, 11);
    for (unsigned threads : {1U, 2U, 4U, 8U}) {
        const auto t0 = Clock::now();
        const auto r = planner.plan_batch(many, threads, Algorithm::Raptor);
        const double s = std::chrono::duration<double>(Clock::now() - t0).count();
        std::size_t answered = 0;
        for (const auto& j : r.journeys) answered += j ? 1 : 0;
        std::printf("  batch RAPTOR, %u thread(s)            %10.0f queries/s (%zu answered)\n",
                    threads, static_cast<double>(many.size()) / s, answered);
    }
}

}  // namespace

int main() {
    run(1.0);
    run(4.0);
    return 0;
}
