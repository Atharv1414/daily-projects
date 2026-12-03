#include "cdrq/format.hpp"

#include <algorithm>
#include <cstdio>

#include "cdrq/csv.hpp"

namespace cdrq {

OutputFormat parse_format(std::string_view name) {
    if (name == "table") {
        return OutputFormat::Table;
    }
    if (name == "csv") {
        return OutputFormat::Csv;
    }
    if (name == "json") {
        return OutputFormat::Json;
    }
    throw QueryError("unknown output format '" + std::string(name) + "' (table, csv, json)");
}

std::string json_quote(std::string_view s) {
    std::string out = "\"";
    for (const char c : s) {
        switch (c) {
            case '"':
                out += "\\\"";
                break;
            case '\\':
                out += "\\\\";
                break;
            case '\n':
                out += "\\n";
                break;
            case '\t':
                out += "\\t";
                break;
            default:
                if (static_cast<unsigned char>(c) < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof buf, "\\u%04x", static_cast<unsigned>(c));
                    out += buf;
                } else {
                    out += c;
                }
        }
    }
    return out + "\"";
}

std::string with_commas(std::size_t n) {
    std::string digits = std::to_string(n);
    std::string out;
    const std::size_t len = digits.size();
    for (std::size_t i = 0; i < len; ++i) {
        out += digits[i];
        if ((len - i - 1) % 3 == 0 && i + 1 < len) {
            out += ',';
        }
    }
    return out;
}

void print_result(std::ostream& out, const ResultSet& result, OutputFormat format) {
    const std::size_t ncols = result.columns.size();
    std::vector<std::vector<std::string>> cells;
    cells.reserve(result.rows.size());
    for (const auto& row : result.rows) {
        std::vector<std::string> line;
        for (std::size_t c = 0; c < ncols; ++c) {
            line.push_back(format_value(row[c], result.types[c]));
        }
        cells.push_back(std::move(line));
    }
    if (format == OutputFormat::Csv) {
        write_csv_row(out, result.columns);
        for (const auto& line : cells) {
            write_csv_row(out, line);
        }
        return;
    }
    if (format == OutputFormat::Json) {
        for (std::size_t r = 0; r < cells.size(); ++r) {
            out << '{';
            for (std::size_t c = 0; c < ncols; ++c) {
                out << (c ? "," : "") << json_quote(result.columns[c]) << ':';
                const Value& v = result.rows[r][c];
                const bool quoted = std::holds_alternative<std::string>(v) ||
                                    result.types[c] == ColumnType::Timestamp ||
                                    result.types[c] == ColumnType::Date;
                if (is_null(v)) {
                    out << "null";
                } else if (quoted) {
                    out << json_quote(cells[r][c]);
                } else {
                    out << cells[r][c];
                }
            }
            out << "}\n";
        }
        return;
    }
    std::vector<std::size_t> width(ncols, 0);
    for (std::size_t c = 0; c < ncols; ++c) {
        width[c] = result.columns[c].size();
        for (const auto& line : cells) {
            width[c] = std::max(width[c], line[c].size());
        }
    }
    const auto rule = [&] {
        for (std::size_t c = 0; c < ncols; ++c) {
            out << (c ? "-+-" : "") << std::string(width[c], '-');
        }
        out << '\n';
    };
    const auto numeric = [&](std::size_t c) {
        return result.types[c] == ColumnType::Int64 || result.types[c] == ColumnType::Float64;
    };
    for (std::size_t c = 0; c < ncols; ++c) {
        out << (c ? " | " : "") << result.columns[c]
            << std::string(width[c] - result.columns[c].size(), ' ');
    }
    out << '\n';
    rule();
    for (const auto& line : cells) {
        for (std::size_t c = 0; c < ncols; ++c) {
            const std::string pad(width[c] - line[c].size(), ' ');
            out << (c ? " | " : "") << (numeric(c) ? pad + line[c] : line[c] + pad);
        }
        out << '\n';
    }
    out << "(" << result.rows.size() << " row" << (result.rows.size() == 1 ? "" : "s") << ")\n";
}

}  // namespace cdrq
