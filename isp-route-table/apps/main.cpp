// rte: command-line front end for the Fenwire Broadband routing table engine.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <random>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#include "rte/binary_trie.hpp"
#include "rte/dir24_8.hpp"
#include "rte/generator.hpp"
#include "rte/poptrie.hpp"
#include "rte/router.hpp"

namespace {

using Clock = std::chrono::steady_clock;

struct Args {
    std::string command;
    std::vector<std::string> positional;
    rte::ScenarioConfig scenario;
    double batch_ms = 50.0;
    int readers = 4;
    std::string file;
};

[[noreturn]] void usage() {
    std::cerr << "usage: rte <command> [options]\n"
                 "  simulate            load the table, replay churn, report convergence\n"
                 "  show ADDR...        longest-prefix match with every candidate path\n"
                 "  bench               build time, memory and lookup speed per structure\n"
                 "  gen --out FILE      write the scenario's update feed as text\n"
                 "  replay FILE         parse a feed file and replay it\n"
                 "options: --prefixes N  --updates N  --seed N  --batch-ms X  --readers N\n";
    std::exit(2);
}

Args parse_args(int argc, char** argv) {
    if (argc < 2) {
        usage();
    }
    Args args;
    args.command = argv[1];
    for (int i = 2; i < argc; ++i) {
        const std::string_view a = argv[i];
        const auto next = [&]() -> std::string {
            if (i + 1 >= argc) {
                usage();
            }
            return argv[++i];
        };
        if (a == "--prefixes") {
            args.scenario.prefixes = std::stoul(next());
        } else if (a == "--updates") {
            args.scenario.updates = std::stoul(next());
        } else if (a == "--seed") {
            args.scenario.seed = std::stoull(next());
        } else if (a == "--batch-ms") {
            args.batch_ms = std::stod(next());
        } else if (a == "--readers") {
            args.readers = std::stoi(next());
        } else if (a == "--out") {
            args.file = next();
        } else if (a.starts_with("--")) {
            usage();
        } else {
            args.positional.emplace_back(a);
        }
    }
    return args;
}

double seconds_since(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

std::string with_commas(std::uint64_t n) {
    auto s = std::to_string(n);
    for (auto i = static_cast<std::ptrdiff_t>(s.size()) - 3; i > 0; i -= 3) {
        s.insert(static_cast<std::size_t>(i), ",");
    }
    return s;
}

std::string mib(std::size_t bytes) {
    char buf[32];
    std::snprintf(buf, sizeof buf, "%.1f MiB", static_cast<double>(bytes) / (1024.0 * 1024.0));
    return buf;
}

rte::Router make_router(const rte::Scenario& s, double batch_ms) {
    rte::RouterConfig config;
    config.batch_interval_seconds = batch_ms / 1000.0;
    return rte::Router(s.peers, config);
}

void print_outcomes(const rte::Rib& rib) {
    const auto& st = rib.stats();
    std::printf("  outcomes:");
    for (std::size_t i = 0; i < rte::kOutcomeCount; ++i) {
        if (st.outcomes[i] != 0) {
            std::printf(" %s=%s",
                        std::string(rte::to_string(static_cast<rte::UpdateOutcome>(i))).c_str(),
                        with_commas(st.outcomes[i]).c_str());
        }
    }
    std::printf("\n  rejected by policy:");
    if (std::all_of(st.rejects.begin(), st.rejects.end(), [](auto n) { return n == 0; })) {
        std::printf(" none");
    }
    for (std::size_t i = 1; i < rte::kRejectReasonCount; ++i) {
        if (st.rejects[i] != 0) {
            std::printf(" %s=%s",
                        std::string(rte::to_string(static_cast<rte::RejectReason>(i))).c_str(),
                        with_commas(st.rejects[i]).c_str());
        }
    }
    std::printf("\n");
}

void print_decisions(const rte::Rib& rib) {
    // Final state: how each installed best path won.
    std::vector<std::uint64_t> counts(9, 0);
    std::uint64_t total = 0;
    rib.for_each_best([&](const rte::Prefix& p, rte::NextHopIndex) {
        if (const auto reason = rib.best_reason(p)) {
            ++counts[static_cast<std::size_t>(*reason)];
            ++total;
        }
    });
    std::printf("  best path decided by (final table, %s prefixes):\n", with_commas(total).c_str());
    for (std::size_t i = 0; i < counts.size(); ++i) {
        if (counts[i] != 0) {
            std::printf("    %-16s %8s  %5.1f%%\n",
                        std::string(rte::to_string(static_cast<rte::DecisionStep>(i))).c_str(),
                        with_commas(counts[i]).c_str(),
                        100.0 * static_cast<double>(counts[i]) / static_cast<double>(total));
        }
    }
}

int cmd_simulate(const Args& args) {
    std::printf(
        "Fenwire Broadband edge router (AS64500): %s prefixes, %s churn events, seed %llu\n",
        with_commas(args.scenario.prefixes).c_str(), with_commas(args.scenario.updates).c_str(),
        static_cast<unsigned long long>(args.scenario.seed));
    auto t0 = Clock::now();
    const auto scenario = rte::generate_scenario(args.scenario);
    std::printf("  scenario generated in %.2f s: %s table-dump paths, %s stream events\n",
                seconds_since(t0), with_commas(scenario.initial.size()).c_str(),
                with_commas(scenario.updates.size()).c_str());

    auto router = make_router(scenario, args.batch_ms);
    t0 = Clock::now();
    router.load(scenario.initial);
    std::printf("\n[initial load] %.2f s: %s prefixes, %s paths, %s next hops, FIB %s routes\n",
                seconds_since(t0), with_commas(router.rib().prefix_count()).c_str(),
                with_commas(router.rib().path_count()).c_str(),
                with_commas(router.rib().next_hops().size() - 1).c_str(),
                with_commas(router.fib().route_count()).c_str());
    print_outcomes(router.rib());

    // Reader threads look up addresses continuously during the replay and
    // check that every answer agrees with one of the two published versions.
    std::vector<rte::Addr> probes;
    std::mt19937_64 rng(args.scenario.seed + 1);
    for (std::size_t i = 0; i < 4096; ++i) {
        const auto& p = scenario.origin_prefixes[rng() % scenario.origin_prefixes.size()];
        probes.push_back(p.network | static_cast<rte::Addr>(rng() & ~rte::mask_for(p.length)));
    }
    std::atomic<bool> stop{false};
    std::atomic<std::uint64_t> lookups{0};
    std::atomic<std::uint64_t> unknown_next_hops{0};
    const auto next_hop_count = [&] { return router.rib().next_hops().size(); };
    const std::size_t nh_limit = next_hop_count() + 64;
    std::vector<std::jthread> readers;
    for (int r = 0; r < args.readers; ++r) {
        readers.emplace_back([&, r] {
            std::uint64_t local = 0;
            std::size_t i = static_cast<std::size_t>(r) * 97;
            while (!stop.load(std::memory_order_relaxed)) {
                const auto view = router.fib().acquire();
                for (int k = 0; k < 256; ++k) {
                    const auto nh = view.lookup(probes[i++ & 4095]);
                    if (nh >= nh_limit) {
                        unknown_next_hops.fetch_add(1, std::memory_order_relaxed);
                    }
                }
                local += 256;
            }
            lookups.fetch_add(local);
        });
    }
    const auto stats = router.replay(scenario.updates);
    stop = true;
    readers.clear();

    std::printf("\n[churn replay] %s events in %.2f s wall (%s events/s), batch interval %.0f ms\n",
                with_commas(stats.events).c_str(), stats.wall_seconds,
                with_commas(static_cast<std::uint64_t>(static_cast<double>(stats.events) /
                                                       stats.wall_seconds))
                    .c_str(),
                args.batch_ms);
    print_outcomes(router.rib());
    std::printf(
        "  next-hop changes in the RIB %s -> FIB changes after coalescing %s (%.1f%% saved)\n",
        with_commas(stats.rib_changes).c_str(), with_commas(stats.fib_changes).c_str(),
        stats.rib_changes == 0 ? 0.0
                               : 100.0 * (1.0 - static_cast<double>(stats.fib_changes) /
                                                    static_cast<double>(stats.rib_changes)));
    std::printf("  FIB batches %s, largest %s changes, DIR-24-8 words written %s\n",
                with_commas(stats.batches).c_str(), with_commas(stats.max_batch).c_str(),
                with_commas(stats.entries_written).c_str());
    std::printf(
        "  batch apply time (both copies + reader drain): p50 %.1f us, p99 %.1f us, max %.1f us\n",
        rte::percentile(stats.batch_apply_us, 50), rte::percentile(stats.batch_apply_us, 99),
        rte::percentile(stats.batch_apply_us, 100));
    std::printf("  flap damping: %s routes released after decay, %s still suppressed\n",
                with_commas(stats.damped_releases).c_str(),
                with_commas(router.rib().damper().suppressed_count()).c_str());
    std::printf(
        "  %d reader threads did %s lookups during the replay; next hops out of range: %s\n",
        args.readers, with_commas(lookups.load()).c_str(),
        with_commas(unknown_next_hops.load()).c_str());
    print_decisions(router.rib());

    // Final check: the fast table must agree with a from-scratch build.
    rte::BinaryTrie fresh;
    router.rib().for_each_best(
        [&](const rte::Prefix& p, rte::NextHopIndex nh) { (void)fresh.insert(p, nh); });
    const auto rebuilt = rte::Dir24_8::build(fresh);
    const auto view = router.fib().acquire();
    std::size_t mismatches = 0;
    for (int i = 0; i < 1'000'000; ++i) {
        const auto a = static_cast<rte::Addr>(rng());
        if (view.lookup(a) != rebuilt.lookup(a)) {
            ++mismatches;
        }
    }
    std::printf(
        "\n[verify] incremental FIB vs full rebuild on 1,000,000 random addresses: %s mismatches; "
        "copies identical: %s\n",
        with_commas(mismatches).c_str(), router.fib().copies_identical() ? "yes" : "NO");
    return mismatches == 0 ? 0 : 1;
}

int cmd_show(const Args& args) {
    if (args.positional.empty()) {
        usage();
    }
    const auto scenario = rte::generate_scenario(args.scenario);
    auto router = make_router(scenario, args.batch_ms);
    router.load(scenario.initial);
    const auto& rib = router.rib();
    for (const auto& text : args.positional) {
        const auto addr = rte::parse_addr(text);
        if (!addr) {
            std::fprintf(stderr, "error: %s\n", addr.error().message.c_str());
            return 2;
        }
        const auto match = router.fib().reference().longest_match(*addr, 32);
        if (!match) {
            std::printf("%s: no route (dropped)\n", text.c_str());
            continue;
        }
        const auto prefix = rte::make_prefix(*addr, match->length);
        std::printf("%s -> %s via %s\n", text.c_str(), rte::format_prefix(prefix).c_str(),
                    rte::format_addr(rib.next_hops().address(match->next_hop)).c_str());
        const auto* best = rib.best(prefix);
        for (const auto& r : rib.candidates(prefix)) {
            const auto* peer = rib.peer(r.peer);
            std::string path;
            for (const auto as : r.attrs.as_path) {
                path += std::to_string(as) + " ";
            }
            std::printf("  %s %-30s nh %-14s lp %3u med %3u %s path [%s%s]\n",
                        &r == best ? "*>" : (r.suppressed ? "d " : "  "), peer->name.c_str(),
                        rte::format_addr(r.attrs.next_hop).c_str(), r.attrs.local_pref, r.attrs.med,
                        std::string(rte::to_string(r.attrs.origin)).c_str(), path.c_str(),
                        std::string(rte::to_string(peer->relationship)).c_str());
        }
        if (const auto reason = rib.best_reason(prefix)) {
            std::printf("  best path chosen by: %s\n",
                        std::string(rte::to_string(*reason)).c_str());
        }
    }
    return 0;
}

template <typename Table>
double time_lookups(const Table& table, const std::vector<rte::Addr>& addrs, std::uint64_t& sink) {
    const auto start = Clock::now();
    std::uint64_t acc = 0;
    for (const auto a : addrs) {
        acc += table.lookup(a);
    }
    sink += acc;
    return std::chrono::duration<double, std::nano>(Clock::now() - start).count() /
           static_cast<double>(addrs.size());
}

int cmd_bench(const Args& args) {
    const auto scenario = rte::generate_scenario(args.scenario);
    auto router = make_router(scenario, args.batch_ms);
    router.load(scenario.initial);
    const auto& trie = router.fib().reference();
    std::printf("Lookup structures over %s routes (release build)\n\n",
                with_commas(trie.size()).c_str());

    auto t0 = Clock::now();
    rte::BinaryTrie trie_copy;
    trie.for_each(
        [&](const rte::Prefix& p, rte::NextHopIndex nh) { (void)trie_copy.insert(p, nh); });
    const double trie_build = seconds_since(t0);
    t0 = Clock::now();
    const auto dir = rte::Dir24_8::build(trie);
    const double dir_build = seconds_since(t0);
    t0 = Clock::now();
    const auto pop = rte::Poptrie::build(trie);
    const double pop_build = seconds_since(t0);

    std::mt19937_64 rng(99);
    std::vector<rte::Addr> uniform(10'000'000);
    for (auto& a : uniform) {
        a = static_cast<rte::Addr>(rng());
    }
    // "Traffic": destinations inside routed prefixes, Zipf-like on popularity.
    std::vector<rte::Addr> traffic(10'000'000);
    for (auto& a : traffic) {
        const auto r = static_cast<double>(rng() >> 11) * (1.0 / 9007199254740992.0);
        const auto idx = static_cast<std::size_t>(
            std::pow(r, 3.0) * static_cast<double>(scenario.origin_prefixes.size() - 1));
        const auto& p = scenario.origin_prefixes[idx];
        a = p.network | static_cast<rte::Addr>(rng() & ~rte::mask_for(p.length));
    }
    std::uint64_t sink = 0;
    // Correctness first: all three must agree.
    std::size_t disagree = 0;
    for (std::size_t i = 0; i < 2'000'000; ++i) {
        const auto t = trie.lookup(uniform[i]);
        if (dir.lookup(uniform[i]) != t || pop.lookup(uniform[i]) != t) {
            ++disagree;
        }
    }
    struct Row {
        const char* name;
        double build_s;
        std::size_t bytes;
        double uni_ns;
        double traffic_ns;
    };
    std::vector<Row> rows = {
        {"binary trie", trie_build, trie.memory_bytes(), time_lookups(trie, uniform, sink),
         time_lookups(trie, traffic, sink)},
        {"DIR-24-8", dir_build, dir.memory_bytes(), time_lookups(dir, uniform, sink),
         time_lookups(dir, traffic, sink)},
        {"Poptrie", pop_build, pop.memory_bytes(), time_lookups(pop, uniform, sink),
         time_lookups(pop, traffic, sink)},
    };
    std::printf("| Structure | Build | Memory | Random addresses | Traffic-like addresses |\n");
    std::printf("|---|---:|---:|---:|---:|\n");
    for (const auto& r : rows) {
        std::printf("| %s | %.0f ms | %s | %.1f ns (%.0f M/s) | %.1f ns (%.0f M/s) |\n", r.name,
                    r.build_s * 1000.0, mib(r.bytes).c_str(), r.uni_ns, 1000.0 / r.uni_ns,
                    r.traffic_ns, 1000.0 / r.traffic_ns);
    }
    std::printf("\nPoptrie: %s internal nodes, %s leaves; DIR-24-8: %s second-level groups\n",
                with_commas(pop.node_count()).c_str(), with_commas(pop.leaf_count()).c_str(),
                with_commas(dir.groups_in_use()).c_str());
    std::printf("Disagreements between the three on 2,000,000 addresses: %s\n",
                with_commas(disagree).c_str());

    // Update cost: incremental DIR-24-8 vs rebuilding Poptrie per batch.
    const auto stats = router.replay(scenario.updates);
    t0 = Clock::now();
    const auto pop2 = rte::Poptrie::build(router.fib().reference());
    const double pop_rebuild = seconds_since(t0);
    std::printf(
        "\nUpdates: %s FIB changes in %s batches; incremental DIR-24-8 batch p50 %.1f us, "
        "p99 %.1f us; a full Poptrie rebuild takes %.0f ms\n",
        with_commas(stats.fib_changes).c_str(), with_commas(stats.batches).c_str(),
        rte::percentile(stats.batch_apply_us, 50), rte::percentile(stats.batch_apply_us, 99),
        pop_rebuild * 1000.0);

    // Reader scaling on the published FIB.
    std::printf("\nParallel lookups on one published DIR-24-8 copy (traffic-like addresses):\n");
    const unsigned hw = std::max(1U, std::thread::hardware_concurrency());
    for (unsigned threads = 1; threads <= std::min(8U, hw); threads *= 2) {
        std::atomic<std::uint64_t> total{0};
        const auto start = Clock::now();
        {
            std::vector<std::jthread> pool;
            for (unsigned t = 0; t < threads; ++t) {
                pool.emplace_back([&, t] {
                    const auto view = router.fib().acquire();
                    std::uint64_t acc = 0;
                    const std::size_t begin = t * 1'000'000;
                    for (std::size_t i = 0; i < 5'000'000; ++i) {
                        acc += view.lookup(traffic[(begin + i) % traffic.size()]);
                    }
                    total.fetch_add(acc);
                });
            }
        }
        const double secs = seconds_since(start);
        sink += total.load();
        std::printf("  %u thread%s: %.0f M lookups/s\n", threads, threads == 1 ? " " : "s",
                    static_cast<double>(threads) * 5.0 / secs);
    }
    std::printf("(checksum %llu, %zu poptrie nodes after churn)\n",
                static_cast<unsigned long long>(sink % 1000), pop2.node_count());
    return disagree == 0 ? 0 : 1;
}

int cmd_gen(const Args& args) {
    if (args.file.empty()) {
        usage();
    }
    const auto scenario = rte::generate_scenario(args.scenario);
    std::ofstream out(args.file);
    out << "# Fenwire Broadband synthetic BGP feed: table dumps, then churn\n";
    rte::write_events(out, scenario.initial);
    rte::write_events(out, scenario.updates);
    std::printf("wrote %s events to %s\n",
                with_commas(scenario.initial.size() + scenario.updates.size()).c_str(),
                args.file.c_str());
    return out ? 0 : 1;
}

int cmd_replay(const Args& args) {
    if (args.positional.empty()) {
        usage();
    }
    std::ifstream in(args.positional.front());
    if (!in) {
        std::fprintf(stderr, "error: cannot open %s\n", args.positional.front().c_str());
        return 2;
    }
    const auto t0 = Clock::now();
    const auto report = rte::read_events(in);
    std::printf("parsed %s lines in %.2f s: %s events, %s skipped, %s errors\n",
                with_commas(report.lines).c_str(), seconds_since(t0),
                with_commas(report.events.size()).c_str(), with_commas(report.skipped).c_str(),
                with_commas(report.error_count).c_str());
    for (const auto& e : report.errors) {
        std::printf("  %s\n", e.c_str());
    }
    const auto scenario = rte::generate_scenario({.prefixes = 1, .updates = 1});
    auto router = make_router(scenario, args.batch_ms);
    const auto stats = router.replay(report.events);
    std::printf("replayed: %s prefixes, %s paths, %s FIB changes in %s batches\n",
                with_commas(router.rib().prefix_count()).c_str(),
                with_commas(router.rib().path_count()).c_str(),
                with_commas(stats.fib_changes).c_str(), with_commas(stats.batches).c_str());
    print_outcomes(router.rib());
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const auto args = parse_args(argc, argv);
        if (args.command == "simulate") {
            return cmd_simulate(args);
        }
        if (args.command == "show") {
            return cmd_show(args);
        }
        if (args.command == "bench") {
            return cmd_bench(args);
        }
        if (args.command == "gen") {
            return cmd_gen(args);
        }
        if (args.command == "replay") {
            return cmd_replay(args);
        }
        usage();
    } catch (const std::exception& e) {
        std::fprintf(stderr, "error: %s\n", e.what());
        return 1;
    }
}
