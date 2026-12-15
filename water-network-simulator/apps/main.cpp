#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <exception>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

#include "hyd/generator.hpp"
#include "hyd/inp.hpp"
#include "hyd/isolation.hpp"
#include "hyd/locator.hpp"
#include "hyd/parallel.hpp"
#include "hyd/simulation.hpp"
#include "hyd/solver.hpp"

namespace {

using namespace hyd;
using Clock = std::chrono::steady_clock;

class UsageError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

constexpr const char* kUsage = R"(wns: water network simulator

  wns gen [--out FILE] [--columns N] [--rows N]
                                       write the Thornby sample network as an EPANET file
  wns check [FILE]                     read a network, report problems, summarise it
  wns day [FILE] [--burst NODE] [--hole MM] [--from H] [--until H] [--fixed-demand]
                                       24-hour run, with or without a burst
  wns outage [FILE] [--top N] [--factor F]
                                       shut every valve section in turn and rank the harm
  wns locate [FILE] [--loggers N] [--trials N]
                                       place pressure loggers and find simulated bursts
  wns bench                            solver timings and scaling

FILE is an EPANET .inp file in L/s. Without one, the built-in Thornby network is used.
)";

class Arguments {
  public:
    Arguments(int argc, char** argv) {
        for (int i = 2; i < argc; ++i) {
            const std::string_view word = argv[i];
            if (!word.starts_with("--")) {
                if (file_) throw UsageError("more than one file given");
                file_ = word;
            } else if (word == "--fixed-demand") {
                values_[std::string{word.substr(2)}] = "yes";
            } else if (i + 1 < argc) {
                values_[std::string{word.substr(2)}] = argv[++i];
            } else {
                throw UsageError(std::string{word} + " needs a value");
            }
        }
    }
    [[nodiscard]] const std::optional<std::string>& file() const { return file_; }
    [[nodiscard]] std::optional<std::string> text(const std::string& key) {
        const auto found = values_.find(key);
        if (found == values_.end()) return std::nullopt;
        auto value = found->second;
        values_.erase(found);
        return value;
    }
    [[nodiscard]] double number(const std::string& key, double otherwise) {
        const auto value = text(key);
        if (!value) return otherwise;
        std::size_t used = 0;
        double parsed = 0.0;
        try {
            parsed = std::stod(*value, &used);
        } catch (const std::exception&) {
            used = 0;
        }
        if (used != value->size() || used == 0 || !(parsed >= 0.0)) {
            throw UsageError("--" + key + " needs a number, not '" + *value + "'");
        }
        return parsed;
    }
    void finish() const {
        if (!values_.empty()) throw UsageError("unknown option --" + values_.begin()->first);
    }

  private:
    std::optional<std::string> file_;
    std::map<std::string, std::string> values_;
};

double since(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now() - start).count();
}

Network load(const Arguments& args) {
    if (!args.file()) return make_town();
    auto result = read_inp_file(*args.file());
    for (const auto& w : result.warnings) {
        std::cerr << "warning, line " << w.line << ": " << w.message << '\n';
    }
    if (!result.ok()) {
        for (const auto& e : result.errors) {
            if (e.line > 0) std::cerr << "line " << e.line << ": ";
            std::cerr << e.message << '\n';
        }
        throw std::runtime_error(std::to_string(result.errors.size()) + " problem(s) in " +
                                 *args.file());
    }
    return std::move(result.network);
}

int generate(Arguments& args) {
    const auto path = args.text("out").value_or("data/thornby.inp");
    const TownOptions options{.columns = static_cast<std::size_t>(args.number("columns", 16.0)),
                              .rows = static_cast<std::size_t>(args.number("rows", 14.0))};
    args.finish();
    if (options.columns < 3 || options.rows < 3) throw UsageError("a district is at least 3 x 3");
    const auto net = make_town(options);
    std::ofstream out(path);
    if (!out) throw std::runtime_error("cannot write " + path);
    write_inp(out, net);
    std::printf("wrote %s: %zu nodes, %zu links, %zu valves\n", path.c_str(), net.nodes.size(),
                net.links.size(), net.valves.size());
    return 0;
}

int check(Arguments& args) {
    args.finish();
    const auto net = load(args);
    double demand = 0.0;
    for (const auto& n : net.nodes) demand += n.base_demand;
    std::printf("%s\n  %zu nodes, %zu links, %.1f km of main, %d properties, %.1f L/s average\n",
                net.title.c_str(), net.nodes.size(), net.links.size(), net.pipe_length() / 1000.0,
                net.total_customers(), demand * 1000.0);
    HydraulicSolver solver(net);
    for (const double factor : {0.3, 1.0, 1.95}) {
        const auto conditions = Conditions::from(net, factor);
        const auto state = solver.solve(conditions);
        std::vector<double> pressures;
        for (std::size_t n = 0; n < net.nodes.size(); ++n) {
            if (net.nodes[n].customers > 0) pressures.push_back(state.pressure(net, n));
        }
        std::ranges::sort(pressures);
        std::printf(
            "  demand x%.2f: %2d iterations, pressure min %.1f / median %.1f / max %.1f m, leakage "
            "%.1f L/s, worst node imbalance %.1e L/s%s\n",
            factor, state.iterations, pressures.front(), pressures[pressures.size() / 2],
            pressures.back(), state.total_leakage() * 1000.0,
            solver.worst_imbalance(state) * 1000.0, state.converged ? "" : " NOT CONVERGED");
    }
    return 0;
}

int day(Arguments& args) {
    const auto net = load(args);
    SolverOptions options;
    if (args.text("fixed-demand")) options.demand_model = DemandModel::Fixed;
    const auto burst_node = args.text("burst");
    const double hole = args.number("hole", 120.0) / 1000.0;
    const double from = args.number("from", 6.0) * 3600.0;
    const double until = args.number("until", 14.0) * 3600.0;
    args.finish();
    std::optional<Burst> burst;
    if (burst_node) {
        const auto node = net.find_node(*burst_node);
        if (!node) throw UsageError("no node called '" + *burst_node + "'");
        burst = Burst{*node, orifice_coefficient(hole), from, until};
    }
    HydraulicSolver solver(net, options);
    const auto start = Clock::now();
    const auto result = simulate_day(solver, burst);
    const double elapsed = since(start);

    std::size_t tank = kNone;
    for (std::size_t n = 0; n < net.nodes.size(); ++n) {
        if (net.nodes[n].type == NodeType::Tank) tank = n;
    }
    std::printf(" time   demand  supplied  leaking  lowest pressure    below 10 m   tank  pump\n");
    std::printf("          L/s       L/s      L/s                m  properties      m\n");
    double last_hour = -1.0;
    for (const auto& step : result.steps) {
        const double hour = std::floor(step.time / 3600.0 + 1e-6);
        if (hour == last_hour) continue;  // print on the hour, not at every tank event
        last_hour = hour;
        double lowest = 1e9;
        int low = 0;
        double wanted = 0.0;
        for (std::size_t n = 0; n < net.nodes.size(); ++n) {
            if (!net.nodes[n].fixed_head()) wanted += net.demand_at(n, step.time);
            if (net.nodes[n].customers == 0) continue;
            const double pressure = step.state.pressure(net, n);
            lowest = std::min(lowest, pressure);
            if (pressure < kReferencePressure) low += net.nodes[n].customers;
        }
        bool pumping = false;
        for (std::size_t l = 0; l < net.links.size(); ++l) {
            pumping |= net.links[l].type == LinkType::Pump && step.state.flow[l] > 1e-5;
        }
        std::printf("%02d:%02d  %7.1f  %8.1f  %7.1f  %15.1f  %12d  %5.2f  %s\n",
                    static_cast<int>(hour), static_cast<int>(std::fmod(step.time / 60.0, 60.0)),
                    wanted * 1000.0, step.state.total_delivered() * 1000.0,
                    step.state.total_leakage() * 1000.0, lowest, low,
                    tank == kNone ? 0.0 : step.tank_level[tank], pumping ? "on" : "off");
    }
    const auto& t = result.totals;
    std::printf(
        "\nrequested %.0f m3, delivered %.0f m3 (%.2f%%), leaked %.0f m3 (%.1f%% of supply)\n"
        "low pressure %.0f property-hours, pump %.0f kWh (GBP %.2f at 24p), mass balance error "
        "%.3f m3\n%zu hydraulic steps in %.1f ms, %d not converged\n",
        t.requested, t.delivered, 100.0 * t.delivered / t.requested, t.leaked,
        100.0 * t.leaked / (t.delivered + t.leaked), t.low_pressure_property_hours,
        t.pump_energy_kwh, t.pump_energy_kwh * 0.24,
        t.from_reservoirs - t.delivered - t.leaked - t.tank_change, result.steps.size(),
        elapsed * 1000.0, t.unconverged_steps);
    return 0;
}

int outage(Arguments& args) {
    const auto net = load(args);
    const auto top = static_cast<std::size_t>(args.number("top", 8.0));
    const double factor = args.number("factor", 1.95);
    args.finish();
    const auto plan = find_segments(net);
    std::vector<double> sizes;
    for (const auto& s : plan.segments) {
        if (s.customers > 0) sizes.push_back(s.customers);
    }
    std::ranges::sort(sizes);
    std::printf(
        "%zu valves split the network into %zu sections; median %.0f properties, largest %.0f\n",
        net.valves.size(), plan.segments.size(), sizes[sizes.size() / 2], sizes.back());

    const HydraulicSolver solver(net);
    const auto start = Clock::now();
    const auto serial = rank_outages(solver, plan, factor, 1);
    const double one = since(start);
    const auto again = Clock::now();
    const auto ranked = rank_outages(solver, plan, factor, default_threads());
    const double many = since(again);
    const auto failed = std::ranges::count_if(ranked, [](const auto& i) { return !i.converged; });
    std::printf(
        "%zu shut-offs solved at %.2fx demand: %.2f s on 1 thread, %.2f s on %zu; %d not "
        "converged\n\n",
        ranked.size(), factor, one, many, default_threads(), static_cast<int>(failed));

    std::printf("section at   valves  main m  inside  cut off  low press.  total  unserved L/s\n");
    int worse_than_they_look = 0;
    for (const auto& impact : ranked) {
        const int knock_on = impact.cut_off + impact.low_pressure;
        worse_than_they_look += knock_on > impact.in_segment ? 1 : 0;
    }
    for (std::size_t i = 0; i < std::min(top, ranked.size()); ++i) {
        const auto& impact = ranked[i];
        const auto& s = plan.segments[impact.segment];
        const auto& name =
            s.links.empty() ? net.nodes[s.nodes.front()].id : net.links[s.links.front()].id;
        std::printf("%-12s %6zu %7.0f %7d %8d %11d %6d %13.1f\n", name.c_str(), s.valves.size(),
                    s.pipe_length, impact.in_segment, impact.cut_off, impact.low_pressure,
                    impact.affected(), impact.unserved * 1000.0);
    }
    std::printf("\n%d of %zu sections harm more properties outside the shut area than inside it\n",
                worse_than_they_look, ranked.size());

    std::printf(
        "\nvalves to keep in working order\nvalve on     at node   protects  extra off if "
        "seized\n");
    const auto seized = rank_seized_valves(net, plan);
    for (std::size_t i = 0; i < std::min<std::size_t>(5, seized.size()); ++i) {
        const auto& v = net.valves[seized[i].valve];
        std::printf("%-12s %-9s %8d  %19d\n", net.links[v.link].id.c_str(),
                    net.nodes[v.node].id.c_str(), seized[i].planned_customers,
                    seized[i].extra_customers);
    }
    return 0;
}

int locate(Arguments& args) {
    const auto net = load(args);
    const auto wanted = static_cast<std::size_t>(args.number("loggers", 0.0));
    const auto trials = static_cast<std::size_t>(args.number("trials", 400.0));
    args.finish();
    const HydraulicSolver solver(net);
    const std::vector<std::size_t> counts =
        wanted > 0 ? std::vector{wanted} : std::vector<std::size_t>{6, 12, 24, 48};

    // Loggers go on hydrants; take every eighth junction as having one.
    std::vector<std::size_t> sites;
    for (std::size_t n = 0; n < net.nodes.size(); n += 8) {
        if (!net.nodes[n].fixed_head()) sites.push_back(n);
    }
    for (const double factor : {0.3, 1.5}) {
        const auto start = Clock::now();
        const auto library = build_signatures(
            solver, sites, {.demand_factor = factor, .threads = default_threads()});
        std::printf(
            "\n%s (demand x%.1f): %zu burst and demand scenarios in %.1f s, %zu not converged\n",
            factor < 1.0 ? "Night readings" : "Daytime readings", factor, library.solves,
            since(start), library.unconverged);
        std::printf(
            "loggers  layout  detected  in search area  median error  nearest-logger  main to "
            "walk\n");
        for (const auto count : counts) {
            const auto planned = place_loggers(library, count);
            std::vector<std::size_t> scattered;
            Rng rng(11);
            while (scattered.size() < count) {
                const auto s = rng.below(sites.size());
                if (std::ranges::find(scattered, s) == scattered.end()) scattered.push_back(s);
            }
            for (const bool greedy : {true, false}) {
                const BurstLocator locator(library, greedy ? planned : scattered);
                const auto r = run_trials(solver, library, locator, trials, 2026);
                std::printf("%7zu  %-6s  %7.1f%%  %13.1f%%  %10.0f m  %12.0f m  %9.2f km\n", count,
                            greedy ? "greedy" : "random", r.detected * 100.0, r.covered * 100.0,
                            r.median_error, r.median_baseline, r.median_search_km);
            }
        }
    }
    return 0;
}

int bench(Arguments& args) {
    args.finish();
    std::printf("cold solve from a flat guess, 1.5x demand, best of 5\n");
    std::printf(
        " nodes   links  factor nnz (min-degree)  analyse ms  iterations  solve ms  natural order "
        "nnz  solve ms\n");
    for (const std::size_t side : {16U, 32U, 64U, 128U, 200U}) {
        const auto net = make_grid(side, side);
        const auto start = Clock::now();
        HydraulicSolver solver(net);
        const double analyse = since(start) * 1000.0;
        const auto conditions = Conditions::from(net, 1.5);
        const auto best_of = [&](HydraulicSolver& s, int runs) {
            double best = 1e9;
            int iterations = 0;
            for (int i = 0; i < runs; ++i) {
                const auto t = Clock::now();
                const auto state = s.solve(conditions);
                if (!state.converged) throw std::runtime_error("benchmark did not converge");
                best = std::min(best, since(t) * 1000.0);
                iterations = state.iterations;
            }
            return std::pair{best, iterations};
        };
        const auto [ms, iterations] = best_of(solver, 5);
        std::printf("%6zu  %6zu  %23zu  %10.1f  %10d  %8.2f", net.nodes.size(), net.links.size(),
                    solver.matrix().factor_nonzeros(), analyse, iterations, ms);
        HydraulicSolver natural(net, {.ordering = Ordering::Natural});
        const auto [slow, same] = best_of(natural, side > 64 ? 1 : 3);
        std::printf("  %17zu  %8.2f\n", natural.matrix().factor_nonzeros(), slow);
    }
    const auto net = make_town();
    HydraulicSolver solver(net);
    auto conditions = Conditions::from(net, 1.5);
    const auto before = solver.solve(conditions);
    conditions.leak[*net.find_node("B0100")] += orifice_coefficient(0.05);
    const auto time = [&](const HydraulicState* warm) {
        const auto start = Clock::now();
        int iterations = 0;
        for (int i = 0; i < 200; ++i) iterations = solver.solve(conditions, warm).iterations;
        return std::pair{since(start) * 5.0, iterations};
    };
    const auto [cold, cold_steps] = time(nullptr);
    const auto [warm, warm_steps] = time(&before);
    std::printf(
        "\nThornby with a 50 mm burst: cold start %.2f ms (%d iterations), warm start %.2f ms "
        "(%d)\n",
        cold, cold_steps, warm, warm_steps);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const std::string_view command = argc > 1 ? argv[1] : "help";
        Arguments args(argc, argv);
        if (command == "gen") return generate(args);
        if (command == "check") return check(args);
        if (command == "day") return day(args);
        if (command == "outage") return outage(args);
        if (command == "locate") return locate(args);
        if (command == "bench") return bench(args);
        std::cout << kUsage;
        return command == "help" || command == "--help" ? 0 : 2;
    } catch (const UsageError& e) {
        std::cerr << "error: " << e.what() << "\n\n" << kUsage;
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << '\n';
        return 1;
    }
}
