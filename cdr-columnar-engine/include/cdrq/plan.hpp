// Binder and planner: resolves names against the schema, type-checks, rewrites NOT away
// (so three-valued logic stays correct in a filter that only ever keeps rows), folds
// constants into dictionary codes, and evaluates predicates against zone maps.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "cdrq/sql.hpp"
#include "cdrq/table.hpp"

namespace cdrq {

/// A column, optionally transformed by HOUR/DATE/WEEKDAY, resolved to an index.
struct BoundScalar {
    std::size_t column = 0;
    ScalarFn fn = ScalarFn::None;
    ColumnType source_type = ColumnType::Int64;
    ColumnType out_type = ColumnType::Int64;
    std::string label;
};

/// Applies a scalar function to a raw integer (timestamp) value.
[[nodiscard]] constexpr std::int64_t apply_scalar(ScalarFn fn, std::int64_t v) noexcept {
    switch (fn) {
        case ScalarFn::Hour:
            return (v - floor_div(v, 86400) * 86400) / 3600;
        case ScalarFn::Date:
            return floor_div(v, 86400);
        case ScalarFn::Weekday: {  // ISO: 1 = Monday ... 7 = Sunday; 1970-01-01 was a Thursday
            const std::int64_t d = floor_div(v, 86400) + 3;
            return d - floor_div(d, 7) * 7 + 1;
        }
        case ScalarFn::None:
            break;
    }
    return v;
}

struct BoundPredicate {
    enum class Kind : std::uint8_t {
        True,
        False,
        And,
        Or,
        CompareInt,     // operand op int_value   (also used for Date/Timestamp/Hour)
        CompareDouble,  // operand op double_value
        BetweenInt,     // lo <= operand <= hi, or NOT
        BetweenDouble,
        InSet,  // operand in sorted `set` (dictionary codes or integers), or NOT
        IsNull,
    };
    Kind kind = Kind::True;
    std::vector<BoundPredicate> children;
    BoundScalar operand;
    CompareOp op = CompareOp::Eq;
    std::int64_t lo_int = 0;
    std::int64_t hi_int = 0;
    double lo_double = 0;
    double hi_double = 0;
    std::vector<std::int64_t> set;
    bool negated = false;
};

enum class Tri : std::uint8_t { False, Maybe, True };

/// Whether every, some or no rows of a segment can satisfy the predicate, from zone maps only.
[[nodiscard]] Tri zone_check(const BoundPredicate& p, const Segment& segment);

struct BoundAggregate {
    AggFn fn = AggFn::CountStar;
    BoundScalar arg;
    ColumnType out_type = ColumnType::Int64;
};

struct OutputColumn {
    enum class Source : std::uint8_t { Key, Aggregate, Projection } source;
    std::size_t index;  // into keys, aggregates or projections
    std::string label;
    ColumnType type;
};

struct SortKey {
    std::size_t output;  // index into outputs
    bool descending;
};

struct BoundQuery {
    bool explain = false;
    bool aggregate = false;  // GROUP BY and/or aggregates present
    BoundPredicate filter;
    std::vector<BoundScalar> keys;
    std::vector<BoundAggregate> aggregates;
    std::vector<BoundScalar> projections;
    std::vector<OutputColumn> outputs;
    std::vector<SortKey> order;
    std::optional<std::size_t> limit;
};

/// Resolves a parsed query against a table. Throws QueryError with a helpful message.
[[nodiscard]] BoundQuery bind_query(const Query& query, const Table& table,
                                    std::string_view table_name);

/// Human-readable rendering of a bound predicate, for EXPLAIN.
[[nodiscard]] std::string describe(const BoundPredicate& p, const Table& table);

}  // namespace cdrq
