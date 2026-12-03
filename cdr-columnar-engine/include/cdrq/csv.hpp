// RFC 4180 CSV reading, schema inference and loading into a columnar Table with a
// reject report (bad rows are counted and described, never silently coerced).
#pragma once

#include <cstddef>
#include <istream>
#include <optional>
#include <ostream>
#include <string>
#include <vector>

#include "cdrq/table.hpp"

namespace cdrq {

/// Streaming CSV record reader: handles quoted fields, doubled quotes, embedded commas and
/// embedded newlines, and both LF and CRLF line endings.
class CsvReader {
  public:
    explicit CsvReader(std::istream& in) : in_(in) {}
    /// Reads the next record into `fields`; returns false at end of input.
    /// Throws QueryError on an unterminated quoted field.
    bool next(std::vector<std::string>& fields);
    /// 1-based physical line on which the last record started.
    [[nodiscard]] std::size_t record_line() const noexcept { return record_line_; }

  private:
    std::istream& in_;
    std::size_t line_ = 0;
    std::size_t record_line_ = 0;
};

void write_csv_row(std::ostream& out, const std::vector<std::string>& fields);

struct RejectedRow {
    std::size_t line;
    std::string reason;
};

struct LoadReport {
    std::size_t rows_loaded = 0;
    std::size_t rows_rejected = 0;
    std::size_t nulls = 0;
    std::vector<RejectedRow> samples;  // first few rejects, for the CLI and tests
};

struct LoadOptions {
    std::size_t segment_rows = 65536;
    std::size_t inference_sample = 2000;
    std::size_t max_reject_samples = 10;
    /// Fail the load instead of rejecting if more than this fraction of rows is bad.
    double max_reject_ratio = 0.05;
};

struct LoadResult {
    Table table;
    LoadReport report;
};

/// Infers a column type from sample values: all ints -> INT64, numbers -> FLOAT64,
/// timestamps -> TIMESTAMP, otherwise STRING. Empty strings are NULL and ignored.
[[nodiscard]] ColumnType infer_type(const std::vector<std::string>& samples);

/// Loads CSV with a header row. With `schema` the header must match it; otherwise the
/// schema is inferred from the first `inference_sample` rows.
[[nodiscard]] LoadResult load_csv(std::istream& in, const std::optional<Schema>& schema = {},
                                  const LoadOptions& options = {});

}  // namespace cdrq
