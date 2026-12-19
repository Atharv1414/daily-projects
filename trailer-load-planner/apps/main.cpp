// tlp: plan how to load a multi-drop artic, check the plan and report axle loads.
#include <charconv>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "tlp/io.hpp"
#include "tlp/packer.hpp"

namespace {

constexpr const char* kUsage = R"(usage:
  tlp generate [--seed N] [--drops N] [--fill F] [--trailer NAME] [--out FILE]
  tlp plan MANIFEST [--trailer curtainsider|reefer] [--restarts N] [--threads N] [--seed N]
                    [--no-shift] [--svg FILE] [--csv FILE]
  tlp bench
)";

struct Args {
    std::vector<std::string> positional;
    std::map<std::string, std::string> options;
};

Args parse_args(int argc, char** argv) {
    Args a;
    for (int i = 2; i < argc; ++i) {
        std::string s = argv[i];
        if (s.rfind("--", 0) == 0) {
            const std::string key = s.substr(2);
            if (key == "no-shift") {
                a.options[key] = "1";
            } else if (i + 1 < argc) {
                a.options[key] = argv[++i];
            } else {
                throw std::runtime_error("missing value for --" + key);
            }
        } else {
            a.positional.push_back(std::move(s));
        }
    }
    return a;
}

std::uint64_t to_u64(const Args& a, const std::string& key, std::uint64_t fallback) {
    const auto it = a.options.find(key);
    if (it == a.options.end()) {
        return fallback;
    }
    std::uint64_t v = 0;
    const auto& s = it->second;
    const auto [ptr, ec] = std::from_chars(s.data(), s.data() + s.size(), v);
    if (ec != std::errc{} || ptr != s.data() + s.size()) {
        throw std::runtime_error("--" + key + " needs a whole number");
    }
    return v;
}

tlp::TrailerSpec trailer_option(const Args& a) {
    const auto it = a.options.find("trailer");
    const std::string name = it == a.options.end() ? "curtainsider" : it->second;
    auto t = tlp::trailer_by_name(name);
    if (!t) {
        throw std::runtime_error("unknown trailer '" + name + "' (curtainsider, reefer)");
    }
    return *t;
}

void write_file(const std::string& path, const std::string& text) {
    std::ofstream out(path);
    if (!out) {
        throw std::runtime_error("cannot write " + path);
    }
    out << text;
}

int generate(const Args& a) {
    tlp::GeneratorOptions g;
    g.seed = to_u64(a, "seed", g.seed);
    g.drops = static_cast<int>(to_u64(a, "drops", 4));
    if (const auto it = a.options.find("fill"); it != a.options.end()) {
        g.fill = std::stod(it->second);
    }
    const auto csv = tlp::write_manifest(tlp::generate_manifest(trailer_option(a), g));
    if (const auto it = a.options.find("out"); it != a.options.end()) {
        write_file(it->second, csv);
    } else {
        std::cout << csv;
    }
    return 0;
}

int plan(const Args& a) {
    if (a.positional.empty()) {
        std::cerr << kUsage;
        return 2;
    }
    std::ifstream in(a.positional.front());
    if (!in) {
        std::cerr << "cannot read " << a.positional.front() << '\n';
        return 2;
    }
    std::stringstream buffer;
    buffer << in.rdbuf();
    auto parsed = tlp::parse_manifest(buffer.str());
    if (!parsed) {
        std::cerr << "manifest error: " << parsed.error().message << '\n';
        return 2;
    }
    const auto items = tlp::expand(parsed.value());
    const auto trailer = trailer_option(a);
    tlp::PackOptions o;
    o.restarts = to_u64(a, "restarts", o.restarts);
    o.threads = to_u64(a, "threads", o.threads);
    o.seed = to_u64(a, "seed", o.seed);
    o.optimise_shift = a.options.find("no-shift") == a.options.end();

    tlp::SearchStats stats;
    const auto plan = tlp::plan_load(items, trailer, o, &stats);
    std::cout << tlp::text_report(items, trailer, plan);
    const auto violations = tlp::validate(items, trailer, plan, o.min_support);
    std::cout << "\nIndependent check: "
              << (violations.empty() ? "no violations" : "VIOLATIONS FOUND") << '\n';
    for (const auto& v : violations) {
        std::cout << "  " << tlp::to_string(v.kind) << ": " << v.detail << '\n';
    }
    std::cout << "Searched " << stats.restarts << " restarts on " << stats.threads << " threads in "
              << std::fixed << std::setprecision(1)
              << static_cast<double>(stats.elapsed.count()) / 1000.0 << " ms\n";
    if (const auto it = a.options.find("svg"); it != a.options.end()) {
        write_file(it->second, tlp::plan_svg(items, trailer, plan));
    }
    if (const auto it = a.options.find("csv"); it != a.options.end()) {
        write_file(it->second, tlp::plan_csv(items, plan));
    }
    return violations.empty() && plan.axles_ok ? 0 : 1;
}

int bench() {
    const auto trailer = tlp::curtainsider();
    std::cout << "Manifest  units  restarts  threads   time ms  loaded  volume  worst axle\n";
    for (const std::uint64_t seed : {11ULL, 12ULL, 13ULL}) {
        tlp::GeneratorOptions g;
        g.seed = seed;
        g.drops = 5;
        g.fill = 1.05;
        const auto items = tlp::expand(tlp::generate_manifest(trailer, g));
        for (const std::size_t restarts : {std::size_t{1}, std::size_t{16}, std::size_t{128}}) {
            for (const std::size_t threads : {std::size_t{1}, std::size_t{8}}) {
                if (restarts == 1 && threads > 1) {
                    continue;
                }
                tlp::PackOptions o;
                o.restarts = restarts;
                o.threads = threads;
                tlp::SearchStats stats;
                const auto p = tlp::plan_load(items, trailer, o, &stats);
                std::cout << "seed " << std::setw(3) << seed << std::setw(7) << items.size()
                          << std::setw(10) << restarts << std::setw(9) << threads << std::fixed
                          << std::setprecision(1) << std::setw(10)
                          << static_cast<double>(stats.elapsed.count()) / 1000.0 << std::setw(8)
                          << p.placements.size() << std::setw(7) << 100.0 * p.volume_utilisation
                          << "%" << std::setw(10) << 100.0 * p.axle_utilisation << "%\n";
            }
        }
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << kUsage;
        return 2;
    }
    try {
        const std::string command = argv[1];
        const Args args = parse_args(argc, argv);
        if (command == "generate") {
            return generate(args);
        }
        if (command == "plan") {
            return plan(args);
        }
        if (command == "bench") {
            return bench();
        }
        std::cerr << kUsage;
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << '\n';
        return 2;
    }
}
