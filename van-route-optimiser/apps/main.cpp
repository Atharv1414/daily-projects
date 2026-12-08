// vro: plan a day of parcel deliveries for a fleet of vans.
//
//   vro demo
//   vro generate --customers 400 --seed 7 --out data/
//   vro solve [--stops data/stops.csv | --customers N --seed S] [--iterations I] [--threads T]
//             [--time-limit SEC] [--vans V] [--capacity C] [--routes out.csv] [--svg out.svg]
//             [--manifest N]
//   vro compare [--customers N --seed S] [--iterations I] [--threads T]
//   vro check --stops data/stops.csv --routes routes.csv

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <string>
#include <thread>

#include "vro/construct.hpp"
#include "vro/data.hpp"
#include "vro/local_search.hpp"
#include "vro/solver.hpp"

namespace {

using Args = std::map<std::string, std::string>;

std::optional<Args> parse_args(int argc, char** argv, int first) {
    Args args;
    for (int i = first; i < argc; ++i) {
        std::string key = argv[i];
        if (key.rfind("--", 0) != 0) {
            std::cerr << "unexpected argument: " << key << "\n";
            return std::nullopt;
        }
        key = key.substr(2);
        if (i + 1 >= argc) {
            std::cerr << "--" << key << " needs a value\n";
            return std::nullopt;
        }
        args[key] = argv[++i];
    }
    return args;
}

int int_arg(const Args& args, const std::string& key, int fallback) {
    const auto it = args.find(key);
    if (it == args.end()) return fallback;
    char* end = nullptr;
    const long v = std::strtol(it->second.c_str(), &end, 10);
    if (end == it->second.c_str() || *end != '\0' || v < 0 || v > 10'000'000) {
        std::cerr << "--" << key << " must be a non-negative integer\n";
        std::exit(2);
    }
    return static_cast<int>(v);
}

vro::Fleet fleet_from(const Args& args) {
    vro::Fleet fleet;
    fleet.vans = int_arg(args, "vans", fleet.vans);
    fleet.capacity = int_arg(args, "capacity", fleet.capacity);
    return fleet;
}

std::optional<vro::Instance> load_instance(const Args& args) {
    const vro::Fleet fleet = fleet_from(args);
    vro::DeliveryDay day;
    if (const auto it = args.find("stops"); it != args.end()) {
        auto loaded = vro::read_stops_csv(it->second);
        if (!loaded) {
            std::cerr << loaded.error().message << "\n";
            return std::nullopt;
        }
        day = std::move(loaded).value();
    } else {
        vro::GeneratorConfig gen;
        gen.customers = int_arg(args, "customers", 400);
        gen.seed = static_cast<std::uint64_t>(int_arg(args, "seed", 7));
        gen.fleet = fleet;
        day = vro::generate_day(gen);
    }
    auto inst = vro::Instance::create(std::move(day.depot), std::move(day.customers), fleet);
    if (!inst) {
        std::cerr << "invalid input: " << inst.error().message << "\n";
        return std::nullopt;
    }
    return std::move(inst).value();
}

vro::AlnsConfig alns_from(const Args& args) {
    vro::AlnsConfig cfg;
    cfg.iterations = int_arg(args, "iterations", 4000);
    cfg.seed = static_cast<std::uint64_t>(int_arg(args, "solver-seed", 1));
    cfg.time_limit = std::chrono::seconds(int_arg(args, "time-limit", 0));
    return cfg;
}

int default_threads() {
    return static_cast<int>(std::max(1U, std::min(8U, std::thread::hardware_concurrency())));
}

std::string row(const std::string& name, const vro::Instance& inst, const vro::Solution& sol,
                double seconds) {
    const vro::Kpis k = vro::compute_kpis(inst, sol);
    char buf[200];
    std::snprintf(buf, sizeof buf, "%-26s %5d %7d %9.1f %12s %10s %8.2f\n", name.c_str(), k.vans,
                  k.unassigned, k.km, vro::format_gbp(k.running_cost).c_str(),
                  vro::format_gbp(k.cost_per_drop).c_str(), seconds);
    return buf;
}

double since(std::chrono::steady_clock::time_point t0) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
}

int cmd_generate(const Args& args) {
    vro::GeneratorConfig gen;
    gen.customers = int_arg(args, "customers", 400);
    gen.seed = static_cast<std::uint64_t>(int_arg(args, "seed", 7));
    gen.fleet = fleet_from(args);
    const std::filesystem::path dir = args.contains("out") ? args.at("out") : "data";
    std::filesystem::create_directories(dir);
    vro::write_stops_csv(dir / "stops.csv", vro::generate_day(gen));
    std::cout << "wrote " << gen.customers << " customers to " << (dir / "stops.csv").string()
              << "\n";
    return 0;
}

int cmd_compare(const Args& args) {
    const auto inst = load_instance(args);
    if (!inst) return 1;
    const int threads = int_arg(args, "threads", default_threads());
    const vro::AlnsConfig cfg = alns_from(args);
    std::cout << inst->customers() << " customers, " << inst->total_demand() << " parcels, "
              << inst->fleet().vans << " vans of " << inst->fleet().capacity << " parcels\n\n";
    std::printf("%-26s %5s %7s %9s %12s %10s %8s\n", "method", "vans", "missed", "km", "day cost",
                "per drop", "seconds");

    auto t0 = std::chrono::steady_clock::now();
    const vro::Solution nn = vro::nearest_neighbour(*inst);
    std::cout << row("nearest neighbour", *inst, nn, since(t0));

    t0 = std::chrono::steady_clock::now();
    vro::Solution cw = vro::clarke_wright(*inst);
    std::cout << row("Clarke-Wright savings", *inst, cw, since(t0));

    t0 = std::chrono::steady_clock::now();
    vro::Rng rng(cfg.seed);
    (void)vro::improve(*inst, cw, rng);
    std::cout << row("savings + local search", *inst, cw, since(t0));

    t0 = std::chrono::steady_clock::now();
    const auto single = vro::run_alns(*inst, cw, cfg);
    std::cout << row("ALNS, 1 thread", *inst, single.best, since(t0));

    if (threads > 1) {
        t0 = std::chrono::steady_clock::now();
        const auto multi = vro::solve_parallel(*inst, cw, cfg, threads);
        std::cout << row("ALNS, best of " + std::to_string(threads) + " threads", *inst,
                         multi.best.best, since(t0));
    }
    return 0;
}

int cmd_solve(const Args& args) {
    const auto inst = load_instance(args);
    if (!inst) return 1;
    const int threads = int_arg(args, "threads", default_threads());
    const vro::AlnsConfig cfg = alns_from(args);

    vro::Solution start = vro::clarke_wright(*inst);
    vro::Rng rng(cfg.seed);
    (void)vro::improve(*inst, start, rng);
    const auto result = vro::solve_parallel(*inst, start, cfg, threads);
    const vro::Solution& best = result.best.best;

    std::cout << "best of " << threads << " ALNS workers (worker " << result.best_worker << "), "
              << result.total_iterations << " iterations in "
              << std::to_string(result.seconds).substr(0, 5) << " s\n\n"
              << vro::kpi_summary(*inst, best);

    const auto problems = vro::check_solution(*inst, best);
    std::cout << "independent check: " << (problems.empty() ? "all constraints met" : "FAILED")
              << "\n";
    for (const auto& p : problems) std::cout << "  " << p << "\n";

    const auto& st = result.best.stats;
    std::cout << "\noperator      used  new best  weight\n";
    for (int d = 0; d < vro::kDestroyKinds; ++d) {
        std::printf("%-12s %5d %9d %7.2f\n", vro::destroy_name(static_cast<vro::Destroy>(d)),
                    st.destroy[d].used, st.destroy[d].new_best, st.destroy[d].weight);
    }
    for (int r = 0; r < vro::kRepairKinds; ++r) {
        std::printf("%-12s %5d %9d %7.2f\n", vro::repair_name(static_cast<vro::Repair>(r)),
                    st.repair[r].used, st.repair[r].new_best, st.repair[r].weight);
    }

    const int manifests = int_arg(args, "manifest", 1);
    for (int v = 0; v < manifests && v < static_cast<int>(best.routes.size()); ++v) {
        std::cout << "\n" << vro::van_manifest(*inst, best, static_cast<std::size_t>(v));
    }
    if (const auto it = args.find("routes"); it != args.end()) {
        vro::write_routes_csv(it->second, *inst, best);
        std::cout << "\nroutes written to " << it->second << "\n";
    }
    if (const auto it = args.find("svg"); it != args.end()) {
        std::ofstream(it->second) << vro::render_svg(*inst, best,
                                                     "Van routes from the Daventry hub");
        std::cout << "map written to " << it->second << "\n";
    }
    return problems.empty() ? 0 : 3;
}

int cmd_check(const Args& args) {
    const auto inst = load_instance(args);
    if (!inst) return 1;
    if (!args.contains("routes")) {
        std::cerr << "check needs --routes\n";
        return 2;
    }
    auto sol = vro::read_routes_csv(args.at("routes"), *inst);
    if (!sol) {
        std::cerr << sol.error().message << "\n";
        return 1;
    }
    const auto problems = vro::check_solution(*inst, sol.value());
    std::cout << vro::kpi_summary(*inst, sol.value());
    for (const auto& p : problems) std::cout << "problem: " << p << "\n";
    std::cout << (problems.empty() ? "plan is valid\n" : "plan is NOT valid\n");
    return problems.empty() ? 0 : 3;
}

void usage() {
    std::cout << "usage: vro <demo|generate|solve|compare|check> [--option value ...]\n"
                 "  see the comment at the top of apps/main.cpp or the README for options\n";
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        usage();
        return 2;
    }
    const std::string cmd = argv[1];
    auto args = parse_args(argc, argv, 2);
    if (!args) return 2;
    if (cmd == "demo") {
        Args demo = *args;
        demo.try_emplace("iterations", "3000");
        demo.try_emplace("manifest", "1");
        return cmd_compare(demo) == 0 ? (std::cout << "\n", cmd_solve(demo)) : 1;
    }
    if (cmd == "generate") return cmd_generate(*args);
    if (cmd == "solve") return cmd_solve(*args);
    if (cmd == "compare") return cmd_compare(*args);
    if (cmd == "check") return cmd_check(*args);
    usage();
    return 2;
}
