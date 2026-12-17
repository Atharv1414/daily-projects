// catloss: a flood catastrophe loss engine for an invented UK region, Wexmoor Vale.
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#include "cat/metrics.hpp"
#include "cat/region.hpp"
#include "cat/simulation.hpp"

namespace {

using cat::Basis;

struct Options {
    std::string command = "summary";
    std::map<std::string, std::string> values;
    std::vector<std::string> flags;
    std::vector<std::string> positional;

    [[nodiscard]] bool flag(std::string_view name) const {
        return std::find(flags.begin(), flags.end(), name) != flags.end();
    }
    [[nodiscard]] std::optional<std::string> value(const std::string& name) const {
        const auto it = values.find(name);
        if (it == values.end()) return std::nullopt;
        return it->second;
    }
    [[nodiscard]] std::uint64_t number(const std::string& name, std::uint64_t fallback) const {
        const auto v = value(name);
        if (!v) return fallback;
        char* end = nullptr;
        const unsigned long long n = std::strtoull(v->c_str(), &end, 10);
        if (end != v->c_str() + v->size())
            throw std::invalid_argument("--" + name + " needs a whole number");
        return n;
    }
    [[nodiscard]] double real(const std::string& name, double fallback) const {
        const auto v = value(name);
        if (!v) return fallback;
        char* end = nullptr;
        const double n = std::strtod(v->c_str(), &end);
        if (end != v->c_str() + v->size())
            throw std::invalid_argument("--" + name + " needs a number");
        return n;
    }
};

const std::vector<std::string> kValueOptions{"years",     "seed",      "threads", "clustered",
                                             "programme", "portfolio", "ylt",     "top",
                                             "locations", "sigma"};

Options parse(int argc, char** argv) {
    Options o;
    std::vector<std::string> args(argv + 1, argv + argc);
    std::size_t i = 0;
    if (!args.empty() && args[0].rfind("--", 0) != 0) o.command = args[i++];
    for (; i < args.size(); ++i) {
        const std::string& a = args[i];
        if (a.rfind("--", 0) != 0) {
            o.positional.push_back(a);
            continue;
        }
        const std::string name = a.substr(2);
        if (std::find(kValueOptions.begin(), kValueOptions.end(), name) != kValueOptions.end()) {
            if (i + 1 >= args.size()) throw std::invalid_argument(a + " needs a value");
            o.values[name] = args[++i];
        } else {
            o.flags.push_back(name);
        }
    }
    return o;
}

std::string money(double v) {
    char buf[64];
    const double a = std::abs(v);
    if (a >= 1e9) {
        std::snprintf(buf, sizeof buf, "£%.2fbn", v / 1e9);
    } else if (a >= 1e6) {
        std::snprintf(buf, sizeof buf, "£%.1fm", v / 1e6);
    } else if (a >= 1e3) {
        std::snprintf(buf, sizeof buf, "£%.0fk", v / 1e3);
    } else {
        std::snprintf(buf, sizeof buf, "£%.0f", v);
    }
    return buf;
}

std::string pct(double v) {
    char buf[32];
    std::snprintf(buf, sizeof buf, "%.2f%%", 100.0 * v);
    return buf;
}

struct World {
    cat::Region region;
    cat::Programme programme;
};

World load(const Options& o) {
    cat::RegionConfig cfg;
    cfg.locations = static_cast<std::uint32_t>(o.number("locations", cfg.locations));
    World w;
    if (const auto path = o.value("portfolio")) {
        w.region = cat::generate_hazard(cfg);
        std::ifstream in(*path);
        if (!in) throw std::runtime_error("cannot open " + *path);
        auto p = cat::read_portfolio_csv(in, w.region.grid.cell_count());
        if (!p) throw std::runtime_error(*path + ": " + p.error().message);
        w.region.portfolio = std::move(p).value();
    } else {
        w.region = cat::generate_region(cfg);
    }
    w.programme = cat::default_programme();
    if (const auto path = o.value("programme")) {
        std::ifstream in(*path);
        if (!in) throw std::runtime_error("cannot open " + *path);
        auto p = cat::read_programme(in);
        if (!p) throw std::runtime_error(*path + ": " + p.error().message);
        w.programme = std::move(p).value();
    }
    return w;
}

unsigned thread_count(const Options& o) {
    const unsigned hw = std::max(1U, std::thread::hardware_concurrency());
    return static_cast<unsigned>(o.number("threads", hw));
}

cat::SimulationConfig sim_config(const Options& o) {
    cat::SimulationConfig c;
    c.years = o.number("years", c.years);
    c.seed = o.number("seed", c.seed);
    c.secondary_uncertainty = !o.flag("no-su");
    c.event_damage_sigma = o.real("sigma", c.event_damage_sigma);
    if (o.value("clustered")) {
        c.frequency = cat::FrequencyModel::NegativeBinomial;
        c.dispersion = o.real("clustered", 2.0);
    }
    return c;
}

constexpr std::array<double, 7> kReturnPeriods{10, 25, 50, 100, 200, 250, 500};

int cmd_summary(const Options& o) {
    const World w = load(o);
    const auto& r = w.region;
    std::printf("Wexmoor Vale: %u x %u cells of 500 m (%.0f x %.0f km)\n", r.grid.width,
                r.grid.height, r.grid.width * 0.5, r.grid.height * 0.5);
    std::printf("\nPortfolio: %zu properties, total sum insured %s\n", r.portfolio.locations.size(),
                money(r.portfolio.total_sum_insured()).c_str());
    std::array<std::size_t, cat::kConstructionCount> by_construction{};
    std::size_t commercial = 0;
    for (const auto& l : r.portfolio.locations) {
        ++by_construction[static_cast<std::size_t>(l.construction)];
        if (l.occupancy == cat::Occupancy::Commercial) ++commercial;
    }
    for (std::size_t c = 0; c < cat::kConstructionCount; ++c) {
        std::printf("  %-8s %6zu\n",
                    std::string(cat::to_string(static_cast<cat::Construction>(c))).c_str(),
                    by_construction[c]);
    }
    std::printf("  commercial %zu, residential %zu\n", commercial,
                r.portfolio.locations.size() - commercial);
    std::printf("\nTowns:\n  %-15s %7s %9s\n", "town", "share", "defended");
    for (const auto& t : r.towns) {
        std::printf("  %-15s %6.0f%% %9s\n", t.name.c_str(), 100.0 * t.weight,
                    t.defence_rp > 0
                        ? ("1-in-" + std::to_string(static_cast<int>(t.defence_rp))).c_str()
                        : "no");
    }
    std::array<std::size_t, cat::kPerilCount> events{};
    std::array<double, cat::kPerilCount> rate{};
    for (const auto& e : r.catalogue.events()) {
        ++events[static_cast<std::size_t>(e.peril)];
        rate[static_cast<std::size_t>(e.peril)] += e.annual_rate;
    }
    std::printf("\nEvent catalogue: %zu events, %zu footprint cells, %.2f events a year\n",
                r.catalogue.events().size(), r.catalogue.footprint_cells(),
                r.catalogue.total_rate());
    for (std::size_t p = 0; p < cat::kPerilCount; ++p) {
        std::printf("  %-14s %5zu events  %.2f a year\n",
                    std::string(cat::to_string(static_cast<cat::Peril>(p))).c_str(), events[p],
                    rate[p]);
    }
    std::printf("\nReinsurance: %s\n  quota share %.0f%%\n", w.programme.name.c_str(),
                100.0 * w.programme.quota_share);
    for (const auto& l : w.programme.layers) {
        std::printf("  %-14s %s xs %s, %d reinstatement(s), rate on line %.1f%%\n", l.name.c_str(),
                    money(l.limit).c_str(), money(l.retention).c_str(), l.reinstatements,
                    100.0 * l.rate_on_line);
    }
    return 0;
}

void print_ep(const char* title, const cat::LossSummary& s) {
    std::printf("\n%s: AAL %s (± %s standard error)\n", title, money(s.aal).c_str(),
                money(s.aal_se).c_str());
    std::printf("  %12s %12s %12s %12s\n", "return period", "OEP", "AEP", "AEP TVaR");
    for (const auto& p : s.points) {
        std::printf("  %9.0f yr %12s %12s %12s\n", p.return_period, money(p.oep).c_str(),
                    money(p.aep).c_str(), money(p.tvar).c_str());
    }
}

int cmd_run(const Options& o) {
    const World w = load(o);
    cat::ThreadPool pool(thread_count(o));
    const cat::Engine engine(w.region.portfolio, w.region.catalogue, w.region.grid.cell_count(),
                             cat::VulnerabilityModel{}, w.programme);
    const auto config = sim_config(o);
    const auto start = std::chrono::steady_clock::now();
    const auto ylt = engine.simulate(config, pool);
    const double seconds =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    std::printf("%llu years, %s frequency, secondary uncertainty %s, %zu threads: %.2f s\n",
                static_cast<unsigned long long>(config.years),
                config.frequency == cat::FrequencyModel::Poisson ? "Poisson" : "clustered",
                config.secondary_uncertainty ? "on" : "off", pool.size(), seconds);

    print_ep("Gross (after policy excesses)", cat::summarise(ylt, Basis::Gross, kReturnPeriods));
    print_ep("Net of reinsurance", cat::summarise(ylt, Basis::Net, kReturnPeriods));

    std::array<double, cat::kPerilCount> peril{};
    for (const auto& y : ylt.gross_by_peril) {
        for (std::size_t p = 0; p < cat::kPerilCount; ++p) peril[p] += y[p];
    }
    const double total = peril[0] + peril[1] + peril[2];
    std::printf("\nGross AAL by peril:");
    for (std::size_t p = 0; p < cat::kPerilCount; ++p) {
        std::printf("  %s %s (%.0f%%)",
                    std::string(cat::to_string(static_cast<cat::Peril>(p))).c_str(),
                    money(peril[p] / static_cast<double>(ylt.years.size())).c_str(),
                    total > 0 ? 100.0 * peril[p] / total : 0.0);
    }
    std::printf("\n\nLayers:\n  %-14s %10s %9s %9s %10s %10s %8s %8s\n", "layer", "exp. loss",
                "attach", "exhaust", "premium", "reinst.", "LoL", "LR");
    for (const auto& l : cat::summarise_layers(ylt, w.programme)) {
        std::printf("  %-14s %10s %9s %9s %10s %10s %8s %7.0f%%\n", l.name.c_str(),
                    money(l.expected_loss).c_str(), pct(l.attach_probability).c_str(),
                    pct(l.exhaust_probability).c_str(), money(l.premium).c_str(),
                    money(l.expected_reinstatement).c_str(), pct(l.loss_on_line).c_str(),
                    100.0 * l.loss_ratio);
    }
    {
        double recoveries = 0.0;
        double reinstatement = 0.0;
        for (const auto& l : cat::summarise_layers(ylt, w.programme)) {
            recoveries += l.expected_loss;
            reinstatement += l.expected_reinstatement;
        }
        const double spend = w.programme.upfront_premium() + reinstatement;
        std::printf(
            "\nXoL cost: %s upfront + %s expected reinstatements for %s expected recoveries"
            " (margin paid %s a year)\n",
            money(w.programme.upfront_premium()).c_str(), money(reinstatement).c_str(),
            money(recoveries).c_str(), money(spend - recoveries).c_str());
    }
    if (config.years >= 20'000) {
        const auto e = cat::batched_oep(ylt, 200.0, 10);
        std::printf("\n1-in-200 gross OEP over 10 batches: %s ± %s\n", money(e.mean).c_str(),
                    money(e.se).c_str());
    }
    if (const auto path = o.value("ylt")) {
        std::ofstream out(*path);
        out << "year,events,gross_aggregate,gross_max_occurrence,net_aggregate,"
               "net_max_occurrence,reinstatement_premium\n";
        for (std::size_t y = 0; y < ylt.years.size(); ++y) {
            const auto& r = ylt.years[y];
            out << y << ',' << r.events << ',' << r.gross_aggregate << ',' << r.gross_max_occurrence
                << ',' << r.net_aggregate << ',' << r.net_max_occurrence << ','
                << r.reinstatement_premium << '\n';
        }
        std::printf("Wrote the year loss table to %s\n", path->c_str());
    }
    std::printf("checksum %016llx\n", static_cast<unsigned long long>(ylt.checksum()));
    return 0;
}

int cmd_compare(const Options& o) {
    const World w = load(o);
    cat::ThreadPool pool(thread_count(o));
    const cat::Engine engine(w.region.portfolio, w.region.catalogue, w.region.grid.cell_count(),
                             cat::VulnerabilityModel{}, w.programme);
    const auto elt = engine.event_loss_table(pool);
    std::printf("Analytic AAL from the event loss table (mean damage): %s\n\n",
                money(cat::analytic_aal(elt)).c_str());
    struct Variant {
        const char* name;
        bool su;
        double sigma;
        bool clustered;
    };
    const std::array<Variant, 4> variants{{{"mean damage, Poisson (baseline)", false, 0.0, false},
                                           {"+ independent damage spread", true, 0.0, false},
                                           {"+ event-wide damage factor", true, 0.3, false},
                                           {"+ clustered years (k = 2)", true, 0.3, true}}};
    std::printf("%-34s %10s %11s %11s %11s %11s\n", "model", "AAL", "OEP 1-in-100", "OEP 1-in-200",
                "AEP 1-in-200", "net 1-in-200");
    const std::array<double, 2> rps{100.0, 200.0};
    for (const auto& v : variants) {
        auto c = sim_config(o);
        c.secondary_uncertainty = v.su;
        c.event_damage_sigma = v.sigma;
        c.frequency =
            v.clustered ? cat::FrequencyModel::NegativeBinomial : cat::FrequencyModel::Poisson;
        c.dispersion = 2.0;
        const auto ylt = engine.simulate(c, pool);
        const auto g = cat::summarise(ylt, Basis::Gross, rps);
        const auto n = cat::summarise(ylt, Basis::Net, rps);
        std::printf("%-34s %10s %11s %11s %11s %11s\n", v.name, money(g.aal).c_str(),
                    money(g.points[0].oep).c_str(), money(g.points[1].oep).c_str(),
                    money(g.points[1].aep).c_str(), money(n.points[1].aep).c_str());
    }
    return 0;
}

int cmd_events(const Options& o) {
    const World w = load(o);
    cat::ThreadPool pool(thread_count(o));
    const cat::Engine engine(w.region.portfolio, w.region.catalogue, w.region.grid.cell_count(),
                             cat::VulnerabilityModel{}, w.programme);
    auto elt = engine.event_loss_table(pool);
    const double aal = cat::analytic_aal(elt);
    std::sort(elt.begin(), elt.end(), [](const auto& a, const auto& b) {
        return a.annual_rate * a.gross > b.annual_rate * b.gross;
    });
    const auto top = static_cast<std::size_t>(o.number("top", 10));
    std::printf("Events contributing most to the average annual loss (total %s):\n",
                money(aal).c_str());
    std::printf("  %5s %-14s %7s %11s %10s %10s %8s %7s\n", "event", "peril", "source", "1-in",
                "insured", "ground-up", "homes", "AAL %");
    for (std::size_t i = 0; i < std::min(top, elt.size()); ++i) {
        const auto& row = elt[i];
        const auto& e = w.region.catalogue.events()[row.event];
        std::printf("  %5u %-14s %7u %11.1f %10s %10s %8u %6.1f%%\n", row.event,
                    std::string(cat::to_string(e.peril)).c_str(), e.source, e.return_period,
                    money(row.gross).c_str(), money(row.ground_up).c_str(), row.properties,
                    100.0 * row.annual_rate * row.gross / aal);
    }
    return 0;
}

int cmd_bench(const Options& o) {
    const World w = load(o);
    const cat::Engine engine(w.region.portfolio, w.region.catalogue, w.region.grid.cell_count(),
                             cat::VulnerabilityModel{}, w.programme);
    auto config = sim_config(o);
    config.years = o.number("years", 20'000);
    const unsigned hw = std::max(1U, std::thread::hardware_concurrency());
    std::printf("%llu years with secondary uncertainty, %zu properties, %zu events\n",
                static_cast<unsigned long long>(config.years), w.region.portfolio.locations.size(),
                w.region.catalogue.events().size());
    std::printf("  %7s %9s %12s %9s %8s %18s\n", "threads", "seconds", "years/s", "speed-up",
                "steals", "checksum");
    double base = 0.0;
    for (unsigned t = 1; t <= hw; t *= 2) {
        cat::ThreadPool pool(t);
        const auto start = std::chrono::steady_clock::now();
        const auto ylt = engine.simulate(config, pool);
        const double s =
            std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        if (t == 1) base = s;
        std::printf("  %7u %9.2f %12.0f %8.2fx %8zu %18llx\n", t, s,
                    static_cast<double>(config.years) / s, base / s, pool.steals(),
                    static_cast<unsigned long long>(ylt.checksum()));
        if (t * 2 > hw && t != hw) t = hw / 2;  // finish on the full machine
    }
    return 0;
}

int cmd_export(const Options& o) {
    if (o.positional.empty()) throw std::invalid_argument("export-portfolio needs a file name");
    const World w = load(o);
    std::ofstream out(o.positional[0]);
    cat::write_portfolio_csv(out, w.region.portfolio.locations);
    std::printf("Wrote %zu properties to %s\n", w.region.portfolio.locations.size(),
                o.positional[0].c_str());
    return 0;
}

void usage() {
    std::puts(
        "usage: catloss <command> [options]\n"
        "  summary                  region, book, catalogue and reinsurance\n"
        "  run                      simulate years and print EP curves and layer results\n"
        "  compare                  baseline vs secondary uncertainty vs clustering\n"
        "  events [--top N]         events driving the average annual loss\n"
        "  bench [--years N]        years per second for 1..all threads\n"
        "  export-portfolio FILE    write the generated book as CSV\n"
        "options: --years N --seed S --threads T --no-su --sigma S --clustered K\n"
        "         --portfolio FILE --programme FILE --ylt FILE --locations N");
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Options o = parse(argc, argv);
        if (o.command == "summary") return cmd_summary(o);
        if (o.command == "run") return cmd_run(o);
        if (o.command == "compare") return cmd_compare(o);
        if (o.command == "events") return cmd_events(o);
        if (o.command == "bench") return cmd_bench(o);
        if (o.command == "export-portfolio") return cmd_export(o);
        usage();
        return o.command == "help" || o.flag("help") ? 0 : 2;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "catloss: %s\n", e.what());
        return 1;
    }
}
