// rjp: command-line front end for the rail journey planner.
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <map>
#include <string>
#include <vector>

#include "rjp/csa.hpp"
#include "rjp/disruption.hpp"
#include "rjp/generator.hpp"
#include "rjp/gtfs.hpp"
#include "rjp/profile.hpp"
#include "rjp/raptor.hpp"

namespace {

using namespace rjp;

constexpr const char* kUsage = R"(rjp - rail journey planner (CSA + RAPTOR)

Usage:
  rjp demo
  rjp generate --out DIR [--seed N] [--density X]
  rjp stations [--gtfs DIR]
  rjp plan --from CODE --to CODE --at HH:MM [--gtfs DIR] [--algo raptor|csa]
           [--window HH:MM] [--disrupt SPEC]...

  --window HH:MM   list every non-dominated journey leaving between --at and this time
  --disrupt SPEC   cancel:TRIP | delay:TRIP:STATION:MINUTES[:RECOVERY] | close:CODE
Without --gtfs the built-in synthetic GB timetable (seed 42) is used.
)";

struct Args {
    std::string command;
    std::map<std::string, std::string> options;
    std::vector<std::string> disruptions;
};

Args parse_args(int argc, char** argv) {
    Args a;
    if (argc > 1) {
        a.command = argv[1];
    }
    for (int i = 2; i < argc; ++i) {
        std::string key = argv[i];
        if (key.rfind("--", 0) != 0 || i + 1 >= argc) {
            throw std::runtime_error("unexpected argument " + key);
        }
        std::string value = argv[++i];
        if (key == "--disrupt") {
            a.disruptions.push_back(value);
        } else {
            a.options[key.substr(2)] = value;
        }
    }
    return a;
}

Network load(const Args& a) {
    if (const auto it = a.options.find("gtfs"); it != a.options.end()) {
        auto net = load_gtfs(it->second);
        if (!net) {
            throw std::runtime_error(net.error().message);
        }
        return std::move(net).value();
    }
    return generate_network();
}

const std::string& option(const Args& a, const std::string& key) {
    const auto it = a.options.find(key);
    if (it == a.options.end()) {
        throw std::runtime_error("missing --" + key);
    }
    return it->second;
}

StationId station(const Network& net, const std::string& code) {
    const auto id = net.find_station(code);
    if (!id) {
        throw std::runtime_error("unknown station code " + code + " (try `rjp stations`)");
    }
    return *id;
}

Time time_arg(const Args& a, const std::string& key) {
    const auto it = a.options.find(key);
    if (it == a.options.end()) {
        throw std::runtime_error("missing --" + key);
    }
    const auto t = parse_time(it->second);
    if (!t) {
        throw std::runtime_error("bad time for --" + key + ": " + it->second);
    }
    return *t;
}

void print_pareto(const Network& net, const Query& q) {
    Raptor raptor(net);
    const auto t0 = std::chrono::steady_clock::now();
    const auto options = raptor.pareto(q);
    const auto us =
        std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() - t0)
            .count();
    std::cout << net.station(q.from).name << " -> " << net.station(q.to).name << ", leaving after "
              << format_time(q.depart) << "\n";
    if (options.empty()) {
        std::cout << "  no journey found\n";
        return;
    }
    for (std::size_t i = 0; i < options.size(); ++i) {
        std::cout << "\nOption " << (i + 1) << " (" << options[i].trains() << " train(s)):\n"
                  << format_journey(net, options[i]);
    }
    const auto& s = raptor.last_stats();
    std::cout << "\nRAPTOR: " << s.rounds << " rounds, " << s.routes_scanned << " route scans, "
              << s.stops_visited << " stop visits, " << us << " us\n";
}

int cmd_plan(const Args& a) {
    Network net = load(a);
    if (!a.disruptions.empty()) {
        std::vector<Disruption> ds;
        for (const auto& spec : a.disruptions) {
            auto d = parse_disruption(spec);
            if (!d) {
                throw std::runtime_error(d.error().message);
            }
            ds.push_back(std::move(d).value());
        }
        DisruptionReport report;
        auto disrupted = apply_disruptions(net, ds, &report);
        if (!disrupted) {
            throw std::runtime_error(disrupted.error().message);
        }
        net = std::move(disrupted).value();
        std::cout << "Disruptions: " << report.trips_cancelled << " cancelled, "
                  << report.trips_delayed << " delayed, " << report.calls_removed
                  << " calls removed\n\n";
    }
    const Query q{station(net, option(a, "from")), station(net, option(a, "to")), time_arg(a, "at"),
                  8};
    if (a.options.contains("window")) {
        const auto board = profile_search(net, q.from, q.to, q.depart, time_arg(a, "window"));
        std::cout << "Departure board " << net.station(q.from).code << " -> "
                  << net.station(q.to).code << " (" << board.size() << " non-dominated journeys)\n";
        for (const auto& j : board) {
            std::cout << "  " << format_time(j.departure()) << " -> " << format_time(j.arrival())
                      << "  " << format_duration(j.arrival() - j.departure()) << ", " << j.changes()
                      << " change(s)\n";
        }
        return 0;
    }
    const auto algo = a.options.contains("algo") ? a.options.at("algo") : "raptor";
    if (algo == "csa") {
        ConnectionScan csa(net);
        const auto j = csa.earliest_arrival(q);
        if (!j) {
            std::cout << "no journey found\n";
            return 1;
        }
        std::cout << format_journey(net, *j) << "CSA scanned "
                  << csa.last_stats().connections_scanned << " connections\n";
        return 0;
    }
    print_pareto(net, q);
    return 0;
}

int cmd_demo() {
    const Network net = generate_network();
    std::cout << "Synthetic GB timetable: " << net.station_count() << " stations, "
              << net.trip_count() << " trains, " << net.connections().size() << " connections, "
              << net.routes().size() << " routes, " << net.footpaths().size() << " footpaths\n\n";
    const auto id = [&](const char* c) { return *net.find_station(c); };
    print_pareto(net, Query{id("PAD"), id("NCL"), hms(8, 0), 8});
    std::cout << "\n----\n";
    print_pareto(net, Query{id("BRI"), id("SCA"), hms(9, 30), 8});

    std::cout << "\n---- Disruption: the first King's Cross to Edinburgh train after 08:25 is "
                 "cancelled\n";
    ConnectionScan csa(net);
    const Query q{id("KGX"), id("EDB"), hms(8, 25), 8};
    const auto before = csa.earliest_arrival(q);
    std::cout << "Before:\n" << format_journey(net, *before);
    const auto trip_id = net.trip(*before->legs.front().trip).id;
    const std::vector<Disruption> ds{CancelTrip{trip_id}};
    const auto after_net = apply_disruptions(net, ds);
    ConnectionScan csa2(after_net.value());
    const auto after = csa2.earliest_arrival(q);
    std::cout << "After cancelling " << trip_id << ":\n"
              << format_journey(after_net.value(), *after);
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Args a = parse_args(argc, argv);
        if (a.command == "demo") {
            return cmd_demo();
        }
        if (a.command == "plan") {
            return cmd_plan(a);
        }
        if (a.command == "stations") {
            const Network net = load(a);
            for (const auto& s : net.stations()) {
                std::cout << s.code << "  " << s.name << " (min change "
                          << format_duration(s.min_change) << ")\n";
            }
            return 0;
        }
        if (a.command == "generate") {
            GeneratorConfig cfg;
            if (a.options.contains("seed")) {
                cfg.seed = std::stoull(a.options.at("seed"));
            }
            if (a.options.contains("density")) {
                cfg.density = std::stod(a.options.at("density"));
            }
            const auto net = generate_network(cfg);
            write_gtfs(net, option(a, "out"));
            std::cout << "wrote " << net.trip_count() << " trips, " << net.connections().size()
                      << " connections to " << a.options.at("out") << "\n";
            return 0;
        }
        std::cout << kUsage;
        return a.command.empty() || a.command == "help" ? 0 : 2;
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
}
