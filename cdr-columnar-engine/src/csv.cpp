#include "cdrq/csv.hpp"

#include <deque>

namespace cdrq {

bool CsvReader::next(std::vector<std::string>& fields) {
    fields.clear();
    std::string line;
    if (!std::getline(in_, line)) {
        return false;
    }
    ++line_;
    record_line_ = line_;
    std::string field;
    bool in_quotes = false;
    bool any = false;
    while (true) {
        for (std::size_t i = 0; i < line.size(); ++i) {
            const char c = line[i];
            any = true;
            if (in_quotes) {
                if (c == '"') {
                    if (i + 1 < line.size() && line[i + 1] == '"') {
                        field.push_back('"');
                        ++i;
                    } else {
                        in_quotes = false;
                    }
                } else {
                    field.push_back(c);
                }
            } else if (c == '"') {
                in_quotes = true;
            } else if (c == ',') {
                fields.push_back(std::move(field));
                field.clear();
            } else if (c == '\r' && i + 1 == line.size()) {
                // CRLF line ending
            } else {
                field.push_back(c);
            }
        }
        if (!in_quotes) {
            break;
        }
        if (!std::getline(in_, line)) {
            throw QueryError("unterminated quoted field starting on line " +
                             std::to_string(record_line_));
        }
        ++line_;
        field.push_back('\n');
    }
    if (any || !fields.empty()) {
        fields.push_back(std::move(field));
    }
    return true;
}

void write_csv_row(std::ostream& out, const std::vector<std::string>& fields) {
    for (std::size_t i = 0; i < fields.size(); ++i) {
        if (i > 0) {
            out << ',';
        }
        const std::string& f = fields[i];
        if (f.find_first_of(",\"\n\r") == std::string::npos) {
            out << f;
            continue;
        }
        out << '"';
        for (const char c : f) {
            if (c == '"') {
                out << '"';
            }
            out << c;
        }
        out << '"';
    }
    out << '\n';
}

ColumnType infer_type(const std::vector<std::string>& samples) {
    // A type wins if at least 99% of non-empty samples parse as it, so one corrupt value in
    // the sample does not turn a timestamp column into a string column; the corrupt rows are
    // then rejected by the loader with a line number instead.
    std::size_t total = 0;
    std::size_t ints = 0;
    std::size_t nums = 0;
    std::size_t stamps = 0;
    for (const std::string& s : samples) {
        if (s.empty()) {
            continue;
        }
        ++total;
        ints += parse_int(s) ? 1U : 0U;
        nums += parse_double(s) ? 1U : 0U;
        stamps += s.size() >= 10 && parse_timestamp(s) ? 1U : 0U;
    }
    if (total == 0) {
        return ColumnType::String;
    }
    const auto enough = [total](std::size_t n) { return n * 100 >= total * 99; };
    if (enough(ints)) {
        return ColumnType::Int64;
    }
    if (enough(nums)) {
        return ColumnType::Float64;
    }
    if (enough(stamps)) {
        return ColumnType::Timestamp;
    }
    return ColumnType::String;
}

namespace {

struct Record {
    std::size_t line;
    std::vector<std::string> fields;
};

/// Validates and appends one record; returns an error description instead on failure.
std::optional<std::string> append_record(TableBuilder& builder, const Record& rec,
                                         std::size_t& nulls) {
    const Schema& schema = builder.schema();
    if (rec.fields.size() != schema.size()) {
        return "expected " + std::to_string(schema.size()) + " fields, found " +
               std::to_string(rec.fields.size());
    }
    // Validate everything first so a bad row never leaves a half-appended record.
    for (std::size_t c = 0; c < schema.size(); ++c) {
        const std::string& f = rec.fields[c];
        if (f.empty()) {
            continue;
        }
        const ColumnType t = schema.at(c).type;
        const bool ok = (t == ColumnType::Int64 && parse_int(f)) ||
                        (t == ColumnType::Float64 && parse_double(f)) ||
                        (t == ColumnType::Timestamp && parse_timestamp(f)) ||
                        (t == ColumnType::Date && parse_timestamp(f)) || t == ColumnType::String;
        if (!ok) {
            return "column '" + schema.at(c).name + "': cannot parse '" + f + "' as " +
                   std::string(type_name(t));
        }
    }
    for (std::size_t c = 0; c < schema.size(); ++c) {
        const std::string& f = rec.fields[c];
        const bool null = f.empty();
        nulls += null ? 1U : 0U;
        switch (schema.at(c).type) {
            case ColumnType::Int64:
                builder.append_int(c, null ? std::nullopt : parse_int(f));
                break;
            case ColumnType::Float64:
                builder.append_double(c, null ? std::nullopt : parse_double(f));
                break;
            case ColumnType::Timestamp:
                builder.append_int(c, null ? std::nullopt : parse_timestamp(f));
                break;
            case ColumnType::Date:
                builder.append_int(
                    c, null ? std::nullopt
                            : std::optional<std::int64_t>(floor_div(*parse_timestamp(f), 86400)));
                break;
            case ColumnType::String:
                builder.append_string(c, null ? std::nullopt : std::optional<std::string_view>(f));
                break;
        }
    }
    builder.end_row();
    return std::nullopt;
}

}  // namespace

LoadResult load_csv(std::istream& in, const std::optional<Schema>& schema,
                    const LoadOptions& options) {
    CsvReader reader(in);
    std::vector<std::string> header;
    if (!reader.next(header) || header.empty()) {
        throw QueryError("CSV input is empty: a header row is required");
    }
    std::deque<Record> buffered;
    Schema resolved;
    if (schema) {
        if (schema->size() != header.size()) {
            throw QueryError("header has " + std::to_string(header.size()) +
                             " columns but the schema has " + std::to_string(schema->size()));
        }
        for (std::size_t i = 0; i < header.size(); ++i) {
            if (schema->find(header[i]) != i) {
                throw QueryError("header column " + std::to_string(i + 1) + " is '" + header[i] +
                                 "', expected '" + schema->at(i).name + "'");
            }
        }
        resolved = *schema;
    } else {
        std::vector<std::vector<std::string>> samples(header.size());
        std::vector<std::string> fields;
        while (buffered.size() < options.inference_sample && reader.next(fields)) {
            if (fields.size() == header.size()) {
                for (std::size_t c = 0; c < fields.size(); ++c) {
                    samples[c].push_back(fields[c]);
                }
            }
            buffered.push_back({reader.record_line(), fields});
        }
        std::vector<ColumnDef> defs;
        for (std::size_t c = 0; c < header.size(); ++c) {
            defs.push_back({header[c], infer_type(samples[c])});
        }
        resolved = Schema(std::move(defs));
    }

    TableBuilder builder(resolved, options.segment_rows);
    LoadReport report;
    const auto consume = [&](const Record& rec) {
        if (rec.fields.empty()) {
            return;  // blank line
        }
        if (auto err = append_record(builder, rec, report.nulls)) {
            ++report.rows_rejected;
            if (report.samples.size() < options.max_reject_samples) {
                report.samples.push_back({rec.line, std::move(*err)});
            }
        } else {
            ++report.rows_loaded;
        }
    };
    for (const Record& rec : buffered) {
        consume(rec);
    }
    Record rec;
    while (reader.next(rec.fields)) {
        rec.line = reader.record_line();
        consume(rec);
    }
    const std::size_t total = report.rows_loaded + report.rows_rejected;
    if (total > 0 && static_cast<double>(report.rows_rejected) >
                         options.max_reject_ratio * static_cast<double>(total)) {
        throw QueryError("too many malformed rows: " + std::to_string(report.rows_rejected) +
                         " of " + std::to_string(total) + " rejected");
    }
    return {std::move(builder).finish(), std::move(report)};
}

}  // namespace cdrq
