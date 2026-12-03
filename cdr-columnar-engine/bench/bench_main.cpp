// End-to-end benchmarks. Build with: cmake --preset release -DBUILD_BENCHMARKS=ON
//   ./build/release/cdrq_bench [rows]
// Prints a Markdown table: median of 5 runs per configuration (the naive interpreter runs once).
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "cdrq/csv.hpp"
#include "cdrq/executor.hpp"
#include "cdrq/generator.hpp"
#include "cdrq/naive.hpp"

namespace {

using Clock = std::chrono::steady_clock;

double ms_since(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

template <class F>
double median_ms(F f, int runs = 5) {
    std::vector<double> t;
    for (int i = 0; i < runs; ++i) {
        const auto start = Clock::now();
        f();
        t.push_back(ms_since(start));
    }
    std::sort(t.begin(), t.end());
    return t[t.size() / 2];
}

struct Case {
    const char* name;
    const char* sql;
};

}  // namespace

int main(int argc, char** argv) {
    const std::size_t rows = argc > 1 ? static_cast<std::size_t>(std::stoull(argv[1])) : 2'000'000;
    const unsigned hw = std::max(1U, std::thread::hardware_concurrency());

    cdrq::GeneratorOptions g;
    g.rows = rows;
    std::stringstream csv;
    auto start = Clock::now();
    cdrq::generate_cdr_csv(csv, g);
    const double gen_ms = ms_since(start);
    const double csv_mb = static_cast<double>(csv.str().size()) / (1024.0 * 1024.0);

    start = Clock::now();
    cdrq::LoadOptions lo;
    lo.segment_rows = 65536;
    const cdrq::LoadResult loaded = cdrq::load_csv(csv, cdrq::cdr_schema(), lo);
    const double load_ms = ms_since(start);
    const cdrq::Table& table = loaded.table;

    std::printf("rows: %zu, CSV %.0f MiB, columnar %.0f MiB, %zu segments, %u hardware threads\n",
                table.row_count(), csv_mb,
                static_cast<double>(table.memory_bytes()) / (1024.0 * 1024.0),
                table.segments().size(), hw);
    std::printf("generate: %.0f ms, load+encode: %.0f ms (%.2f M rows/s)\n\n", gen_ms, load_ms,
                static_cast<double>(table.row_count()) / load_ms / 1000.0);

    const std::vector<Case> cases{
        {"Revenue by tariff (dense agg, full scan)",
         "SELECT tariff, COUNT(*), SUM(charge_pence) FROM cdr GROUP BY tariff"},
        {"Selective filter + group (1 region, voice)",
         "SELECT HOUR(started_at), COUNT(*), AVG(duration_s) FROM cdr WHERE region = 'Wales' "
         "AND event_type = 'voice' GROUP BY HOUR(started_at)"},
        {"Last 3 days (zone-map pruning)",
         "SELECT region, COUNT(*), SUM(data_mb) FROM cdr WHERE started_at >= "
         "'2026-11-28' GROUP BY region"},
        {"High-cardinality hash agg (per subscriber)",
         "SELECT subscriber, COUNT(*), SUM(charge_pence) FROM cdr WHERE tariff = 'PAYG' "
         "GROUP BY subscriber ORDER BY 3 DESC LIMIT 10"},
        {"COUNT DISTINCT cells per day",
         "SELECT DATE(started_at), COUNT(DISTINCT cell_id) FROM cdr GROUP BY DATE(started_at)"},
    };

    std::printf(
        "| Query | naive row-at-a-time | vectorised, 1 thread | vectorised, %u threads "
        "| speed-up vs naive | rows matched | segments skipped |\n",
        hw);
    std::printf("|---|---:|---:|---:|---:|---:|---:|\n");
    for (const Case& c : cases) {
        const auto bound = cdrq::bind_query(cdrq::parse_sql(c.sql), table, "cdr");
        cdrq::ExecOptions one;
        one.threads = 1;
        cdrq::ExecOptions many;
        many.threads = hw;
        cdrq::QueryResult last;
        const double t1 = median_ms([&] { last = cdrq::execute_bound(table, bound, one); });
        const double tn = median_ms([&] { last = cdrq::execute_bound(table, bound, many); });
        const double naive = median_ms([&] { (void)cdrq::execute_naive(table, "cdr", c.sql); }, 1);
        std::printf("| %s | %.0f ms | %.1f ms | %.1f ms | %.0fx | %zu | %zu/%zu |\n", c.name, naive,
                    t1, tn, naive / tn, last.stats.rows_matched, last.stats.segments_pruned,
                    last.stats.segments_total);
    }

    // Zone maps on vs off for the time-window query.
    const auto bound = cdrq::bind_query(cdrq::parse_sql(cases[2].sql), table, "cdr");
    cdrq::ExecOptions on;
    on.threads = 1;
    cdrq::ExecOptions off = on;
    off.use_zone_maps = false;
    const double with_zones = median_ms([&] { (void)cdrq::execute_bound(table, bound, on); });
    const double without = median_ms([&] { (void)cdrq::execute_bound(table, bound, off); });
    std::printf(
        "\nzone maps (last-3-days query, 1 thread): %.1f ms with, %.1f ms without "
        "(%.1fx)\n",
        with_zones, without, without / with_zones);

    // Batch size sweep for the full-scan aggregate.
    const auto full = cdrq::bind_query(cdrq::parse_sql(cases[0].sql), table, "cdr");
    std::printf("batch size sweep (revenue by tariff, 1 thread):");
    for (const std::size_t b : {64U, 1024U, 4096U, 16384U, 65536U}) {
        cdrq::ExecOptions o;
        o.threads = 1;
        o.batch_rows = b;
        std::printf(" %zu=%.1fms", b,
                    median_ms([&] { (void)cdrq::execute_bound(table, full, o); }));
    }
    std::printf("\n");
    return 0;
}
