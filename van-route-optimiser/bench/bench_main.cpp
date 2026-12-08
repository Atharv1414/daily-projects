// Timings for each stage at three sizes, and quality versus thread count.
// Build with: cmake --preset release -DBUILD_BENCHMARKS=ON && cmake --build --preset release

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <thread>

#include "vro/construct.hpp"
#include "vro/data.hpp"
#include "vro/local_search.hpp"
#include "vro/solver.hpp"

namespace {

using Clock = std::chrono::steady_clock;

volatile int g_sink = 0;

double ms_since(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

vro::Instance make(int customers) {
    vro::GeneratorConfig cfg;
    cfg.customers = customers;
    cfg.fleet.vans = std::max(4, customers / 20);
    vro::DeliveryDay day = vro::generate_day(cfg);
    return std::move(vro::Instance::create(day.depot, day.customers, cfg.fleet)).value();
}

}  // namespace

int main() {
    std::printf("%-9s %10s %10s %10s %12s %12s\n", "stops", "matrix ms", "savings ms", "LS ms",
                "ALNS it/s", "Schedule ns");
    for (const int n : {200, 400, 800}) {
        auto t0 = Clock::now();
        const vro::Instance inst = make(n);
        const double matrix = ms_since(t0);

        t0 = Clock::now();
        vro::Solution sol = vro::clarke_wright(inst);
        const double savings = ms_since(t0);

        t0 = Clock::now();
        vro::Rng rng(1);
        (void)vro::improve(inst, sol, rng);
        const double ls = ms_since(t0);

        vro::AlnsConfig cfg;
        cfg.iterations = 1000;
        t0 = Clock::now();
        const auto r = vro::run_alns(inst, sol, cfg);
        const double its = r.stats.iterations / (ms_since(t0) / 1000.0);

        // O(1) insertion feasibility checks on the longest route.
        const auto& longest =
            *std::max_element(r.best.routes.begin(), r.best.routes.end(),
                              [](const auto& a, const auto& b) { return a.size() < b.size(); });
        const vro::Schedule sched(inst, longest);
        int feasible = 0;
        constexpr int kReps = 2'000'000;
        t0 = Clock::now();
        for (int i = 0; i < kReps; ++i) {
            const int u = 1 + i % inst.customers();
            feasible +=
                sched.can_insert(inst, u, static_cast<std::size_t>(i) % (sched.size() + 1)) ? 1 : 0;
        }
        const double ns = ms_since(t0) * 1e6 / kReps;
        g_sink += feasible;  // keeps the loop from being optimised away
        std::printf("%-9d %10.1f %10.1f %10.1f %12.0f %12.1f\n", n, matrix, savings, ls, its, ns);
    }

    std::printf("\nparallel multi-start, 400 stops, 3000 iterations per worker\n");
    std::printf("%-8s %10s %14s %14s\n", "threads", "seconds", "best worker", "worst worker");
    const vro::Instance inst = make(400);
    vro::Solution start = vro::clarke_wright(inst);
    vro::Rng rng(1);
    (void)vro::improve(inst, start, rng);
    vro::AlnsConfig cfg;
    cfg.iterations = 3000;
    const unsigned hw = std::max(1U, std::thread::hardware_concurrency());
    for (const int t : {1, 2, 4, 8}) {
        if (static_cast<unsigned>(t) > hw) break;
        const auto r = vro::solve_parallel(inst, start, cfg, t);
        const auto [lo, hi] = std::minmax_element(r.worker_costs.begin(), r.worker_costs.end());
        std::printf("%-8d %10.2f %14s %14s\n", t, r.seconds, vro::format_gbp(*lo).c_str(),
                    vro::format_gbp(*hi).c_str());
    }
    return 0;
}
