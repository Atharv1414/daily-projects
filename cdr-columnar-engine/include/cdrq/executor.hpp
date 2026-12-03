// Vectorised, morsel-parallel query execution over a columnar Table.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "cdrq/plan.hpp"
#include "cdrq/table.hpp"

namespace cdrq {

struct ExecOptions {
    unsigned threads = 0;           // 0 = std::thread::hardware_concurrency()
    std::size_t batch_rows = 4096;  // rows per vector batch (fits comfortably in L1/L2)
    bool use_zone_maps = true;
    std::size_t dense_group_limit = 1U << 16U;  // max slots for array-indexed aggregation
};

struct ExecStats {
    std::size_t segments_total = 0;
    std::size_t segments_pruned = 0;
    std::size_t segments_full_match = 0;  // filter skipped: zone maps proved every row matches
    std::size_t rows_scanned = 0;
    std::size_t rows_matched = 0;
    std::size_t groups = 0;
    unsigned threads = 1;
    std::string strategy;  // "projection", "single group", "dense array", "hash table"
    double millis = 0;
};

struct ResultSet {
    std::vector<std::string> columns;
    std::vector<ColumnType> types;
    std::vector<std::vector<Value>> rows;
};

struct QueryResult {
    ResultSet result;
    ExecStats stats;
    std::string plan;           // always filled, printed for EXPLAIN / --explain
    bool explain_only = false;  // EXPLAIN: nothing was executed
};

/// Parses, binds and runs `sql` against `table`, which is addressed as `table_name`.
[[nodiscard]] QueryResult execute(const Table& table, std::string_view table_name,
                                  std::string_view sql, const ExecOptions& options = {});

/// Runs an already-bound query (used by benchmarks to exclude parse time).
[[nodiscard]] QueryResult execute_bound(const Table& table, const BoundQuery& query,
                                        const ExecOptions& options = {});

/// Filters rows [base, base + n) of a segment into `sel` (row indexes within the segment).
/// Exposed for unit tests of the kernels.
void filter_batch(const BoundPredicate& p, const Segment& segment, std::size_t base, std::size_t n,
                  std::vector<std::uint32_t>& sel);

}  // namespace cdrq
