// Rendering of result sets as aligned text tables, CSV or JSON lines.
#pragma once

#include <ostream>
#include <string>

#include "cdrq/executor.hpp"

namespace cdrq {

enum class OutputFormat : std::uint8_t { Table, Csv, Json };

/// Parses "table", "csv" or "json"; throws QueryError otherwise.
[[nodiscard]] OutputFormat parse_format(std::string_view name);

void print_result(std::ostream& out, const ResultSet& result, OutputFormat format);

/// Escapes a string for inclusion in a JSON document (quotes included).
[[nodiscard]] std::string json_quote(std::string_view s);

/// "1,234,567" style grouping for counts in reports.
[[nodiscard]] std::string with_commas(std::size_t n);

}  // namespace cdrq
