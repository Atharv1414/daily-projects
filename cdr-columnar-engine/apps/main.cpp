// cdrq: command-line front end.
//
//   cdrq generate --rows 1000000 --out cdr.csv [--seed 42] [--malformed 0.001]
//   cdrq query --csv cdr.csv [--threads 8] [--format table|csv|json] [--explain] [--stats]
//              [--naive] "SELECT ..."
//   cdrq demo [--rows 500000]
#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "cdrq/csv.hpp"
#include "cdrq/executor.hpp"
#include "cdrq/format.hpp"
#include "cdrq/generator.hpp"
#include "cdrq/naive.hpp"

namespace {

constexpr const char* kUsage = R"(usage:
  cdrq generate --rows N --out FILE [--seed S] [--malformed RATE]
  cdrq query --csv FILE [--threads N] [--segment-rows N] [--format table|csv|json]
             [--explain] [--stats] [--naive] [--no-zone-maps] "SQL"
  cdrq demo [--rows N] [--threads N]
The table is always called 'cdr'.)";

/// Bad command-line usage (as opposed to a bad query): the usage text is printed.
class UsageError : public cdrq::QueryError {
  public:
    using cdrq::QueryError::QueryError;
};

struct Args {
    std::string command;
    std::map<std::string, std::string> options;
    std::vector<std::string> positional;

    [[nodiscard]] bool flag(const std::string& name) const { return options.count(name) > 0; }
    [[nodiscard]] std::string get(const std::string& name, const std::string& fallback) const {
        const auto it = options.find(name);
        return it == options.end() ? fallback : it->second;
    }
    [[nodiscard]] std::size_t size(const std::string& name, std::size_t fallback) const {
        const auto it = options.find(name);
        if (it == options.end()) {
            return fallback;
        }
        const auto v = cdrq::parse_int(it->second);
        if (!v || *v < 0) {
            throw UsageError("--" + name + " needs a non-negative integer");
        }
        return static_cast<std::size_t>(*v);
    }
};

Args parse_args(int argc, char** argv) {
    static const std::vector<std::string> kFlags{"explain", "stats", "naive", "no-zone-maps"};
    Args a;
    const std::vector<std::string> raw(argv + 1, argv + argc);
    if (raw.empty()) {
        throw UsageError("missing command");
    }
    a.command = raw[0];
    for (std::size_t i = 1; i < raw.size(); ++i) {
        const std::string& s = raw[i];
        if (s.rfind("--", 0) == 0) {
            const std::string name = s.substr(2);
            if (std::find(kFlags.begin(), kFlags.end(), name) != kFlags.end()) {
                a.options[name] = "1";
            } else if (i + 1 < raw.size()) {
                a.options[name] = raw[++i];
            } else {
                throw UsageError("option --" + name + " needs a value");
            }
        } else {
            a.positional.push_back(s);
        }
    }
    return a;
}

void print_stats(const cdrq::ExecStats& s) {
    std::cerr << "-- " << cdrq::with_commas(s.rows_scanned) << " rows scanned, "
              << cdrq::with_commas(s.rows_matched) << " matched; segments: " << s.segments_pruned
              << "/" << s.segments_total << " skipped by zone maps, " << s.segments_full_match
              << " fully matching; " << s.strategy << ", " << s.threads << " thread(s); "
              << s.millis << " ms\n";
}

cdrq::LoadResult load_file(const std::string& path, std::size_t segment_rows) {
    std::ifstream in(path);
    if (!in) {
        throw cdrq::QueryError("cannot open '" + path + "'");
    }
    cdrq::LoadOptions lo;
    lo.segment_rows = segment_rows;
    const auto start = std::chrono::steady_clock::now();
    cdrq::LoadResult r = cdrq::load_csv(in, std::nullopt, lo);
    const double ms =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    std::cerr << "-- loaded " << cdrq::with_commas(r.report.rows_loaded) << " rows into "
              << r.table.segments().size() << " segment(s) in " << static_cast<long long>(ms)
              << " ms; " << r.report.rows_rejected << " rejected\n";
    for (const auto& rej : r.report.samples) {
        std::cerr << "--   line " << rej.line << ": " << rej.reason << '\n';
    }
    return r;
}

int cmd_generate(const Args& a) {
    cdrq::GeneratorOptions g;
    g.rows = a.size("rows", 200'000);
    g.seed = a.size("seed", 42);
    if (a.flag("malformed")) {
        g.malformed_rate = cdrq::parse_double(a.get("malformed", "0")).value_or(0.0);
    }
    const std::string out_path = a.get("out", "");
    if (out_path.empty()) {
        cdrq::generate_cdr_csv(std::cout, g);
        return 0;
    }
    std::ofstream out(out_path);
    if (!out) {
        throw cdrq::QueryError("cannot write '" + out_path + "'");
    }
    const std::size_t n = cdrq::generate_cdr_csv(out, g);
    std::cerr << "-- wrote " << cdrq::with_commas(n) << " CDRs to " << out_path << '\n';
    return 0;
}

int cmd_query(const Args& a) {
    if (a.positional.empty()) {
        throw UsageError("query needs an SQL string");
    }
    const std::string sql = a.positional.front();
    const auto loaded = load_file(a.get("csv", "cdr.csv"), a.size("segment-rows", 65536));
    const cdrq::OutputFormat fmt = cdrq::parse_format(a.get("format", "table"));
    if (a.flag("naive")) {
        const auto start = std::chrono::steady_clock::now();
        const cdrq::ResultSet r = cdrq::execute_naive(loaded.table, "cdr", sql);
        cdrq::print_result(std::cout, r, fmt);
        std::cerr << "-- naive interpreter: "
                  << std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() -
                                                               start)
                         .count()
                  << " ms\n";
        return 0;
    }
    cdrq::ExecOptions eo;
    eo.threads = static_cast<unsigned>(a.size("threads", 0));
    eo.use_zone_maps = !a.flag("no-zone-maps");
    const cdrq::QueryResult r = cdrq::execute(loaded.table, "cdr", sql, eo);
    if (a.flag("explain") || r.explain_only) {
        std::cout << r.plan;
    }
    if (!r.explain_only) {
        cdrq::print_result(std::cout, r.result, fmt);
    }
    if (a.flag("stats")) {
        print_stats(r.stats);
    }
    return 0;
}

int cmd_demo(const Args& a) {
    cdrq::GeneratorOptions g;
    g.rows = a.size("rows", 500'000);
    std::stringstream csv;
    cdrq::generate_cdr_csv(csv, g);
    cdrq::LoadOptions lo;
    lo.segment_rows = 16384;
    const cdrq::LoadResult loaded = cdrq::load_csv(csv, cdrq::cdr_schema(), lo);
    std::cout << "Loaded " << cdrq::with_commas(loaded.report.rows_loaded) << " CDRs into "
              << loaded.table.segments().size() << " segments ("
              << loaded.table.memory_bytes() / (1024 * 1024) << " MiB columnar)\n\n";
    const std::vector<std::pair<std::string, std::string>> queries{
        {"Revenue by tariff (pence)",
         "SELECT tariff, COUNT(*) AS events, SUM(charge_pence) AS revenue_p, "
         "COUNT(DISTINCT subscriber) AS subs FROM cdr GROUP BY tariff ORDER BY revenue_p DESC"},
        {"Dropped-call rate by region, weekday evenings",
         "SELECT region, COUNT(*) AS calls, AVG(dropped) AS drop_rate FROM cdr "
         "WHERE event_type = 'voice' AND WEEKDAY(started_at) <= 5 "
         "AND HOUR(started_at) BETWEEN 17 AND 20 GROUP BY region ORDER BY drop_rate DESC LIMIT 5"},
        {"Roaming data in the week of 16 November",
         "SELECT country, COUNT(*) AS sessions, SUM(data_mb) AS total_mb, MAX(data_mb) AS "
         "biggest_mb FROM cdr WHERE event_type = 'data' AND country != 'GB' AND started_at "
         "BETWEEN '2026-11-16' AND '2026-11-22 23:59:59' GROUP BY country ORDER BY total_mb DESC"},
        {"Busiest cells (London, morning peak)",
         "SELECT cell_id, COUNT(*) AS events FROM cdr WHERE region = 'London' AND "
         "HOUR(started_at) IN (7, 8, 9) GROUP BY cell_id ORDER BY events DESC LIMIT 5"},
        {"Unrated records (rating failures) per day, last week",
         "SELECT DATE(started_at) AS day, COUNT(*) AS unrated FROM cdr WHERE charge_pence IS "
         "NULL AND started_at >= '2026-11-24' GROUP BY DATE(started_at) ORDER BY day"},
    };
    cdrq::ExecOptions eo;
    eo.threads = static_cast<unsigned>(a.size("threads", 0));
    for (const auto& [title, sql] : queries) {
        std::cout << "== " << title << "\n" << sql << "\n\n";
        const cdrq::QueryResult r = cdrq::execute(loaded.table, "cdr", sql, eo);
        cdrq::print_result(std::cout, r.result, cdrq::OutputFormat::Table);
        const auto& s = r.stats;
        std::cout << "   segments skipped " << s.segments_pruned << "/" << s.segments_total
                  << ", rows matched " << cdrq::with_commas(s.rows_matched) << ", " << s.strategy
                  << "\n\n";
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Args a = parse_args(argc, argv);
        if (a.command == "generate") {
            return cmd_generate(a);
        }
        if (a.command == "query") {
            return cmd_query(a);
        }
        if (a.command == "demo") {
            return cmd_demo(a);
        }
        if (a.command == "help" || a.command == "--help") {
            std::cout << kUsage << '\n';
            return 0;
        }
        throw UsageError("unknown command '" + a.command + "'");
    } catch (const UsageError& e) {
        std::cerr << "error: " << e.what() << "\n\n" << kUsage << '\n';
        return 2;
    } catch (const cdrq::QueryError& e) {
        std::cerr << "error: " << e.what();
        if (e.position() != cdrq::QueryError::npos) {
            std::cerr << " (at character " << e.position() + 1 << ")";
        }
        std::cerr << '\n';
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "fatal: " << e.what() << '\n';
        return 1;
    }
}
