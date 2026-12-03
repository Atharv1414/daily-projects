// Shared fixtures for the test suite.
#pragma once

#include <sstream>
#include <string>

#include "cdrq/csv.hpp"
#include "cdrq/executor.hpp"
#include "cdrq/generator.hpp"

namespace cdrq::fixtures {

/// Builds a table from inline CSV (header + rows) with small segments so pruning is visible.
inline Table table_from_csv(const std::string& csv, std::size_t segment_rows = 4) {
    std::istringstream in(csv);
    LoadOptions o;
    o.segment_rows = segment_rows;
    o.max_reject_ratio = 1.0;
    return load_csv(in, std::nullopt, o).table;
}

/// A small hand-written CDR-like table with NULLs in every interesting place.
inline Table tiny_table() {
    return table_from_csv(
        "id,ts,region,kind,secs,mb,pence\n"
        "1,2026-11-02 08:15:00,London,voice,60,,15\n"
        "2,2026-11-02 09:30:00,London,data,,12.5,3\n"
        "3,2026-11-03 18:00:00,Wales,voice,300,,\n"
        "4,2026-11-03 23:59:59,Wales,sms,,,12\n"
        "5,2026-11-04 07:00:00,Scotland,voice,45,,0\n"
        "6,2026-11-05 12:00:00,,data,,250.0,40\n"
        "7,2026-11-06 17:30:00,London,voice,,,\n"
        "8,2026-11-08 10:00:00,Scotland,data,,0.5,0\n");
}

/// A generated CDR table for integration and differential tests.
inline Table generated_table(std::size_t rows, std::size_t segment_rows = 2048,
                             std::uint64_t seed = 7) {
    GeneratorOptions g;
    g.rows = rows;
    g.seed = seed;
    g.subscribers = 500;
    std::stringstream csv;
    generate_cdr_csv(csv, g);
    LoadOptions o;
    o.segment_rows = segment_rows;
    return load_csv(csv, cdr_schema(), o).table;
}

}  // namespace cdrq::fixtures
