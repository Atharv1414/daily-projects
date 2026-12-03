#include "cdrq/table.hpp"

#include <algorithm>
#include <cctype>
#include <limits>
#include <stdexcept>

namespace cdrq {

namespace {

bool iequals(std::string_view a, std::string_view b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin(), [](char x, char y) {
               return std::tolower(static_cast<unsigned char>(x)) ==
                      std::tolower(static_cast<unsigned char>(y));
           });
}

void compute_zone(const ColumnDef& def, ColumnChunk& chunk, std::size_t rows) {
    ZoneMap zone;
    zone.row_count = rows;
    zone.min_int = std::numeric_limits<std::int64_t>::max();
    zone.max_int = std::numeric_limits<std::int64_t>::min();
    zone.min_double = std::numeric_limits<double>::infinity();
    zone.max_double = -std::numeric_limits<double>::infinity();
    for (std::size_t r = 0; r < rows; ++r) {
        if (chunk.valid[r] == 0U) {
            ++zone.null_count;
            continue;
        }
        switch (def.type) {
            case ColumnType::Int64:
            case ColumnType::Timestamp:
            case ColumnType::Date:
                zone.min_int = std::min(zone.min_int, chunk.ints[r]);
                zone.max_int = std::max(zone.max_int, chunk.ints[r]);
                break;
            case ColumnType::Float64:
                zone.min_double = std::min(zone.min_double, chunk.doubles[r]);
                zone.max_double = std::max(zone.max_double, chunk.doubles[r]);
                break;
            case ColumnType::String:
                if (zone.codes_complete) {
                    const std::uint32_t code = chunk.codes[r];
                    if (std::find(zone.codes.begin(), zone.codes.end(), code) == zone.codes.end()) {
                        if (zone.codes.size() == ZoneMap::kMaxTrackedCodes) {
                            zone.codes_complete = false;
                            zone.codes.clear();
                        } else {
                            zone.codes.push_back(code);
                        }
                    }
                }
                break;
        }
    }
    std::sort(zone.codes.begin(), zone.codes.end());
    chunk.zone = std::move(zone);
}

}  // namespace

Schema::Schema(std::vector<ColumnDef> columns) : columns_(std::move(columns)) {
    for (std::size_t i = 0; i < columns_.size(); ++i) {
        for (std::size_t j = 0; j < i; ++j) {
            if (iequals(columns_[i].name, columns_[j].name)) {
                throw QueryError("duplicate column name '" + columns_[i].name + "'");
            }
        }
    }
}

std::optional<std::size_t> Schema::find(std::string_view name) const {
    for (std::size_t i = 0; i < columns_.size(); ++i) {
        if (iequals(columns_[i].name, name)) {
            return i;
        }
    }
    return std::nullopt;
}

std::uint32_t Dictionary::intern(std::string_view value) {
    if (const auto it = index_.find(value); it != index_.end()) {
        return it->second;
    }
    if (values_.size() >= std::numeric_limits<std::uint32_t>::max()) {
        throw QueryError("dictionary overflow");
    }
    const auto code = static_cast<std::uint32_t>(values_.size());
    values_.emplace_back(value);
    index_.emplace(values_.back(), code);
    return code;
}

std::optional<std::uint32_t> Dictionary::find(std::string_view value) const {
    if (const auto it = index_.find(value); it != index_.end()) {
        return it->second;
    }
    return std::nullopt;
}

Table::Table(Schema schema, std::size_t segment_rows)
    : schema_(std::move(schema)), segment_rows_(segment_rows) {
    if (segment_rows_ == 0) {
        throw std::invalid_argument("segment_rows must be positive");
    }
    dictionaries_.resize(schema_.size());
}

Value Table::cell(std::size_t segment, std::size_t column, std::size_t row) const {
    const ColumnChunk& chunk = segments_.at(segment).columns.at(column);
    if (chunk.valid.at(row) == 0U) {
        return std::monostate{};
    }
    switch (schema_.at(column).type) {
        case ColumnType::Float64:
            return chunk.doubles[row];
        case ColumnType::String:
            return dictionaries_[column].at(chunk.codes[row]);
        default:
            return chunk.ints[row];
    }
}

std::size_t Table::memory_bytes() const noexcept {
    std::size_t bytes = 0;
    for (const Segment& s : segments_) {
        for (const ColumnChunk& c : s.columns) {
            bytes += c.ints.size() * sizeof(std::int64_t) + c.doubles.size() * sizeof(double) +
                     c.codes.size() * sizeof(std::uint32_t) + c.valid.size();
        }
    }
    return bytes;
}

TableBuilder::TableBuilder(Schema schema, std::size_t segment_rows)
    : table_(std::move(schema), segment_rows) {
    current_.columns.resize(table_.schema().size());
}

void TableBuilder::append_int(std::size_t column, std::optional<std::int64_t> v) {
    ColumnChunk& c = current_.columns.at(column);
    c.ints.push_back(v.value_or(0));
    c.valid.push_back(static_cast<std::uint8_t>(v.has_value() ? 1U : 0U));
}

void TableBuilder::append_double(std::size_t column, std::optional<double> v) {
    ColumnChunk& c = current_.columns.at(column);
    c.doubles.push_back(v.value_or(0.0));
    c.valid.push_back(static_cast<std::uint8_t>(v.has_value() ? 1U : 0U));
}

void TableBuilder::append_string(std::size_t column, std::optional<std::string_view> v) {
    ColumnChunk& c = current_.columns.at(column);
    c.codes.push_back(v ? table_.dictionaries_[column].intern(*v) : 0U);
    c.valid.push_back(static_cast<std::uint8_t>(v.has_value() ? 1U : 0U));
}

void TableBuilder::end_row() {
    ++current_.rows;
    for (const ColumnChunk& c : current_.columns) {
        if (c.valid.size() != current_.rows) {
            throw std::logic_error("end_row called before every column received a value");
        }
    }
    if (current_.rows == table_.segment_rows_) {
        seal_segment();
    }
}

void TableBuilder::seal_segment() {
    if (current_.rows == 0) {
        return;
    }
    for (std::size_t i = 0; i < current_.columns.size(); ++i) {
        compute_zone(table_.schema_.at(i), current_.columns[i], current_.rows);
    }
    table_.rows_ += current_.rows;
    table_.segments_.push_back(std::move(current_));
    current_ = Segment{};
    current_.columns.resize(table_.schema().size());
}

Table TableBuilder::finish() && {
    seal_segment();
    return std::move(table_);
}

}  // namespace cdrq
