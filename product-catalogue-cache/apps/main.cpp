// pcc: command-line front end for the product catalogue cache.
//
//   pcc compare  [--products N] [--requests N] [--capacity-pct P] [--seed S]
//   pcc sim      --workload W --policy P [--capacity N] [--products N] [--requests N]
//   pcc demo     [--threads N] [--requests N]
//   pcc repl     [--capacity N] [--policy P]      (reads commands from stdin)

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#include "pcc/protocol.hpp"
#include "pcc/random.hpp"
#include "pcc/sharded_cache.hpp"
#include "pcc/simulator.hpp"
#include "pcc/workload.hpp"

namespace {

using Options = std::map<std::string, std::string, std::less<>>;

Options parse_options(int argc, char** argv, int first) {
    Options options;
    for (int i = first; i < argc; ++i) {
        std::string_view arg = argv[i];
        if (arg.rfind("--", 0) != 0 || i + 1 >= argc) {
            throw std::invalid_argument("expected --name value pairs, got '" + std::string(arg) +
                                        "'");
        }
        options[std::string(arg.substr(2))] = argv[++i];
        (void)arg;
    }
    return options;
}

std::size_t get_size(const Options& o, std::string_view name, std::size_t fallback) {
    const auto it = o.find(name);
    return it == o.end() ? fallback : static_cast<std::size_t>(std::stoull(it->second));
}

double get_double(const Options& o, std::string_view name, double fallback) {
    const auto it = o.find(name);
    return it == o.end() ? fallback : std::stod(it->second);
}

std::string get_string(const Options& o, std::string_view name, std::string fallback) {
    const auto it = o.find(name);
    return it == o.end() ? fallback : it->second;
}

int run_compare(const Options& o) {
    pcc::TraceSpec base;
    base.products = get_size(o, "products", 200'000);
    base.requests = get_size(o, "requests", 2'000'000);
    base.seed = get_size(o, "seed", 42);
    const double pct = get_double(o, "capacity-pct", 1.0);
    const auto capacity = std::max<std::size_t>(
        1, static_cast<std::size_t>(static_cast<double>(base.products) * pct / 100.0));

    std::printf(
        "Catalogue: %zu products, %zu requests per workload, cache = %.2f%% (%zu entries)\n\n",
        base.products, base.requests, pct, capacity);
    std::printf("| Workload | LRU | SLRU | ARC | W-TinyLFU | Belady OPT (ceiling) |\n");
    std::printf("|---|---:|---:|---:|---:|---:|\n");
    for (const pcc::Workload workload : pcc::all_workloads()) {
        pcc::TraceSpec spec = base;
        spec.workload = workload;
        const auto trace = pcc::generate_trace(spec);
        const auto results = pcc::compare_policies(trace, capacity);
        std::printf("| %s |", std::string(pcc::to_string(workload)).c_str());
        double best = 0.0;
        for (std::size_t i = 0; i + 1 < results.size(); ++i) {
            best = std::max(best, results[i].hit_ratio());
        }
        for (std::size_t i = 0; i < results.size(); ++i) {
            const double ratio = results[i].hit_ratio() * 100.0;
            const bool winner = i + 1 < results.size() && results[i].hit_ratio() == best;
            std::printf(winner ? " **%.2f%%** |" : " %.2f%% |", ratio);
        }
        std::printf("\n");
    }
    return 0;
}

int run_sim(const Options& o) {
    pcc::TraceSpec spec;
    const auto workload = pcc::parse_workload(get_string(o, "workload", "steady"));
    const auto policy_kind = pcc::parse_policy_kind(get_string(o, "policy", "wtinylfu"));
    if (!workload || !policy_kind) {
        std::fprintf(stderr, "unknown workload or policy\n");
        return 2;
    }
    spec.workload = *workload;
    spec.products = get_size(o, "products", 200'000);
    spec.requests = get_size(o, "requests", 2'000'000);
    spec.seed = get_size(o, "seed", 42);
    const std::size_t capacity = get_size(o, "capacity", spec.products / 100);
    const auto trace = pcc::generate_trace(spec);
    auto policy = pcc::make_policy(*policy_kind, capacity);
    const auto result = pcc::simulate(*policy, trace);
    std::printf("workload   %s\npolicy     %s\ncapacity   %zu\nrequests   %llu\n",
                std::string(pcc::to_string(*workload)).c_str(), result.policy.c_str(), capacity,
                static_cast<unsigned long long>(result.requests));
    std::printf("hits       %llu\nhit ratio  %.4f\nevictions  %llu\nns/request %.1f\n",
                static_cast<unsigned long long>(result.hits), result.hit_ratio(),
                static_cast<unsigned long long>(result.evictions), result.nanos_per_request);
    if (const auto* tiny = dynamic_cast<const pcc::WTinyLfuPolicy*>(policy.get())) {
        std::printf("window     %zu entries\nadmitted   %llu\nrejected   %llu\n",
                    tiny->window_capacity(), static_cast<unsigned long long>(tiny->admissions()),
                    static_cast<unsigned long long>(tiny->rejections()));
        std::printf("sketch     %zu bytes, %llu agings\n", tiny->sketch().memory_bytes(),
                    static_cast<unsigned long long>(tiny->sketch().resets()));
    }
    return 0;
}

/// Simulates the product API: many threads read product pages through the cache, and a miss
/// costs a (simulated) 2 ms catalogue database query.
int run_demo(const Options& o) {
    const std::size_t threads = get_size(o, "threads", 8);
    const std::size_t per_thread = get_size(o, "requests", 20'000);
    const std::size_t products = 50'000;
    pcc::CacheConfig config;
    config.capacity = 2'000;
    config.default_ttl_ms = 60'000;
    pcc::ShardedCache cache(config);
    std::atomic<std::uint64_t> db_queries{0};
    const auto loader = [&](std::string_view key) {
        db_queries.fetch_add(1, std::memory_order_relaxed);
        std::this_thread::sleep_for(std::chrono::microseconds(200));
        return std::string(R"({"sku":")") + std::string(key) + R"(","price_gbp":19.99})";
    };
    const pcc::ZipfSampler zipf(products, 0.9);
    const auto start = std::chrono::steady_clock::now();
    {
        std::vector<std::jthread> workers;
        for (std::size_t t = 0; t < threads; ++t) {
            workers.emplace_back([&, t] {
                pcc::Rng rng(1000 + t);
                for (std::size_t i = 0; i < per_thread; ++i) {
                    const std::string key = "sku-" + std::to_string(zipf.sample(rng));
                    (void)cache.get_or_load(key, loader);
                }
            });
        }
    }
    const double seconds =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    const auto stats = cache.stats();
    const auto total = static_cast<double>(threads * per_thread);
    std::printf("%zu threads x %zu product-page reads (Zipf 0.9 over %zu SKUs, cache %zu)\n",
                threads, per_thread, products, config.capacity);
    std::printf("catalogue DB queries   %llu (%.1f%% of reads)\n",
                static_cast<unsigned long long>(db_queries.load()),
                100.0 * static_cast<double>(db_queries.load()) / total);
    std::printf("coalesced waits        %llu\n",
                static_cast<unsigned long long>(stats.coalesced_loads));
    std::printf("throughput             %.0f reads/s\n\n", total / seconds);
    std::printf("%s", pcc::format_stats(stats).c_str());
    return 0;
}

int run_repl(const Options& o) {
    pcc::CacheConfig config;
    config.capacity = get_size(o, "capacity", 10'000);
    if (const auto kind = pcc::parse_policy_kind(get_string(o, "policy", "wtinylfu"))) {
        config.policy = *kind;
    }
    pcc::ShardedCache cache(config);
    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty()) {
            continue;
        }
        const auto parsed = pcc::parse_command(line);
        if (!parsed.ok()) {
            std::cout << "-ERR " << parsed.error << '\n';
            continue;
        }
        std::cout << pcc::execute(cache, *parsed.command) << '\n';
        if (std::holds_alternative<pcc::command::Quit>(*parsed.command)) {
            break;
        }
    }
    return 0;
}

void usage() { std::fprintf(stderr, "usage: pcc <compare|sim|demo|repl> [--option value ...]\n"); }

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        usage();
        return 2;
    }
    try {
        const std::string_view command = argv[1];
        const Options options = parse_options(argc, argv, 2);
        if (command == "compare") {
            return run_compare(options);
        }
        if (command == "sim") {
            return run_sim(options);
        }
        if (command == "demo") {
            return run_demo(options);
        }
        if (command == "repl") {
            return run_repl(options);
        }
        usage();
        return 2;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "error: %s\n", error.what());
        return 1;
    }
}
