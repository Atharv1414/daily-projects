// Columnar storage: dictionary-encoded strings, validity bytes, fixed-size segments and
// per-segment zone maps that let the planner skip data without reading it.
#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "cdrq/value.hpp"

namespace cdrq {

struct ColumnDef {
    std::string name;
    ColumnType type;
};

class Schema {
  public:
    Schema() = default;
    explicit Schema(std::vector<ColumnDef> columns);

    [[nodiscard]] std::size_t size() const noexcept { return columns_.size(); }
    [[nodiscard]] const ColumnDef& at(std::size_t i) const { return columns_.at(i); }
    [[nodiscard]] const std::vector<ColumnDef>& columns() const noexcept { return columns_; }
    /// Case-insensitive lookup; returns nullopt for unknown names.
    [[nodiscard]] std::optional<std::size_t> find(std::string_view name) const;

  private:
    std::vector<ColumnDef> columns_;
};

/// Table-wide string dictionary. Codes are dense and assigned in first-seen order, so they
/// are *not* ordered: string columns support equality and IN but not range predicates.
class Dictionary {
  public:
    [[nodiscard]] std::uint32_t intern(std::string_view value);
    [[nodiscard]] std::optional<std::uint32_t> find(std::string_view value) const;
    [[nodiscard]] const std::string& at(std::uint32_t code) const { return values_.at(code); }
    [[nodiscard]] std::size_t size() const noexcept { return values_.size(); }

  private:
    struct Hash {
        using is_transparent = void;
        std::size_t operator()(std::string_view s) const noexcept {
            return std::hash<std::string_view>{}(s);
        }
    };
    std::vector<std::string> values_;
    std::unordered_map<std::string, std::uint32_t, Hash, std::equal_to<>> index_;
};

/// Min/max statistics for one column of one segment.
struct ZoneMap {
    static constexpr std::size_t kMaxTrackedCodes = 32;
    std::int64_t min_int = 0;
    std::int64_t max_int = 0;
    double min_double = 0.0;
    double max_double = 0.0;
    /// Distinct dictionary codes present, kept only while there are few of them.
    std::vector<std::uint32_t> codes;
    bool codes_complete = true;
    std::size_t null_count = 0;
    std::size_t row_count = 0;

    [[nodiscard]] bool all_null() const noexcept { return null_count == row_count; }
    [[nodiscard]] bool has_values() const noexcept { return null_count < row_count; }
};

/// One column's data inside one segment. Exactly one of the value vectors is used.
struct ColumnChunk {
    std::vector<std::int64_t> ints;    // Int64 and Timestamp
    std::vector<double> doubles;       // Float64
    std::vector<std::uint32_t> codes;  // String (dictionary codes)
    std::vector<std::uint8_t> valid;   // 1 = value present, 0 = NULL
    ZoneMap zone;
};

struct Segment {
    std::size_t rows = 0;
    std::vector<ColumnChunk> columns;
};

class Table {
  public:
    Table(Schema schema, std::size_t segment_rows);

    [[nodiscard]] const Schema& schema() const noexcept { return schema_; }
    [[nodiscard]] const std::vector<Segment>& segments() const noexcept { return segments_; }
    [[nodiscard]] const Dictionary& dictionary(std::size_t column) const {
        return dictionaries_.at(column);
    }
    [[nodiscard]] std::size_t row_count() const noexcept { return rows_; }
    [[nodiscard]] std::size_t segment_rows() const noexcept { return segment_rows_; }

    /// Reads one cell back as a Value (used by projections and the reference interpreter).
    [[nodiscard]] Value cell(std::size_t segment, std::size_t column, std::size_t row) const;
    /// Approximate in-memory footprint of the column data.
    [[nodiscard]] std::size_t memory_bytes() const noexcept;

  private:
    friend class TableBuilder;
    Schema schema_;
    std::size_t segment_rows_;
    std::size_t rows_ = 0;
    std::vector<Dictionary> dictionaries_;
    std::vector<Segment> segments_;
};

/// Appends typed rows and seals segments (computing zone maps) as they fill.
class TableBuilder {
  public:
    explicit TableBuilder(Schema schema, std::size_t segment_rows = 65536);

    /// Appends one row of already-validated values; nullopt is NULL.
    void append_int(std::size_t column, std::optional<std::int64_t> v);
    void append_double(std::size_t column, std::optional<double> v);
    void append_string(std::size_t column, std::optional<std::string_view> v);
    /// Must be called once every column has received a value for the row.
    void end_row();

    [[nodiscard]] Table finish() &&;
    [[nodiscard]] const Schema& schema() const noexcept { return table_.schema(); }

  private:
    void seal_segment();
    Table table_;
    Segment current_;
};

}  // namespace cdrq
