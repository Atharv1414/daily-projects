// Throughput and latency benchmarks. Build with: cmake --preset release -DBUILD_BENCHMARKS=ON
#include <chrono>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

#include "pcc/frequency_sketch.hpp"
#include "pcc/policy.hpp"
#include "pcc/random.hpp"
#include "pcc/sharded_cache.hpp"
#include "pcc/simulator.hpp"
#include "pcc/workload.hpp"

namespace {

double seconds_since(std::chrono::steady_clock::time_point start) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
}

void bench_sketch() {
    pcc::FrequencySketch sketch(100'000);
    pcc::Rng rng(1);
    constexpr std::size_t kOps = 20'000'000;
    std::vector<std::uint64_t> keys(4096);
    for (auto& k : keys) {
        k = rng.next();
    }
    const auto start = std::chrono::steady_clock::now();
    std::uint64_t sink = 0;
    for (std::size_t i = 0; i < kOps; ++i) {
        sketch.increment(keys[i & 4095]);
        sink += sketch.estimate(keys[(i * 7) & 4095]);
    }
    const double s = seconds_since(start);
    if (sink == 1) {
        std::puts("");  // keeps the estimates from being optimised away
    }
    std::printf("| Frequency sketch increment + estimate | %.1f ns/op | %.1fM ops/s |\n",
                s * 1e9 / kOps, kOps / s / 1e6);
}

void bench_policies() {
    pcc::TraceSpec spec;
    spec.products = 200'000;
    spec.requests = 5'000'000;
    const auto trace = pcc::generate_trace(spec);
    for (const auto kind : pcc::all_policy_kinds()) {
        auto policy = pcc::make_policy(kind, 2'000);
        const auto result = pcc::simulate(*policy, trace);
        std::printf("| %s policy, single thread | %.1f ns/request | %.1fM requests/s |\n",
                    result.policy.c_str(), result.nanos_per_request,
                    1e3 / result.nanos_per_request);
    }
}

void bench_sharded(std::size_t threads) {
    pcc::CacheConfig config;
    config.capacity = 20'000;
    config.shards = 64;
    pcc::ShardedCache cache(config);
    const pcc::ZipfSampler zipf(200'000, 0.9);
    constexpr std::size_t kOpsPerThread = 1'000'000;
    // Pre-build key strings so the benchmark measures the cache, not std::to_string.
    std::vector<std::string> names(200'000);
    for (std::size_t i = 0; i < names.size(); ++i) {
        names[i] = "sku-" + std::to_string(i);
    }
    const auto start = std::chrono::steady_clock::now();
    {
        std::vector<std::jthread> workers;
        for (std::size_t t = 0; t < threads; ++t) {
            workers.emplace_back([&, t] {
                pcc::Rng rng(77 + t);
                for (std::size_t i = 0; i < kOpsPerThread; ++i) {
                    const auto& key = names[zipf.sample(rng)];
                    if (!cache.get(key)) {
                        cache.put(key, "{\"price_gbp\":12.50}");
                    }
                }
            });
        }
    }
    const double s = seconds_since(start);
    const auto total = static_cast<double>(threads * kOpsPerThread);
    std::printf(
        "| ShardedCache get-or-put, %zu thread%s | %.0f ns/op per thread | %.2fM ops/s (hit ratio "
        "%.1f%%) |\n",
        threads, threads == 1 ? "" : "s", s * 1e9 / total * static_cast<double>(threads),
        total / s / 1e6, cache.stats().hit_ratio() * 100.0);
}

}  // namespace

int main() {
    std::printf("| Benchmark | Latency | Throughput |\n|---|---:|---:|\n");
    bench_sketch();
    bench_policies();
    const unsigned hw = std::max(1U, std::thread::hardware_concurrency());
    for (std::size_t threads = 1; threads <= hw && threads <= 8; threads *= 2) {
        bench_sharded(threads);
    }
    return 0;
}
