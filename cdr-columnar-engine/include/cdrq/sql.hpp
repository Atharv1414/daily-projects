// Lexer, abstract syntax tree and recursive-descent parser for the supported SQL subset:
//
//   [EXPLAIN] SELECT item [, item]* FROM ident
//     [WHERE expr] [GROUP BY scalar [, scalar]*]
//     [ORDER BY (alias | ordinal | item) [ASC|DESC] [, ...]] [LIMIT n]
//
//   item   := * | scalar [AS alias] | agg(...) [AS alias]
//   agg    := COUNT(*) | COUNT([DISTINCT] col) | SUM | AVG | MIN | MAX (scalar)
//   scalar := column | HOUR(col) | DATE(col) | WEEKDAY(col)
//   expr   := OR / AND / NOT / comparison / BETWEEN / [NOT] IN (...) / IS [NOT] NULL
#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "cdrq/value.hpp"

namespace cdrq {

enum class TokenKind : std::uint8_t {
    Identifier,
    Keyword,
    Integer,
    Decimal,
    String,
    Symbol,
    End,
};

struct Token {
    TokenKind kind;
    std::string text;  // keywords are upper-cased; strings are unescaped
    std::size_t position;
};

/// Splits SQL text into tokens. Throws QueryError with the offending position.
[[nodiscard]] std::vector<Token> tokenize(std::string_view sql);

enum class CompareOp : std::uint8_t { Eq, Ne, Lt, Le, Gt, Ge };
enum class AggFn : std::uint8_t { Count, CountStar, CountDistinct, Sum, Avg, Min, Max };
enum class ScalarFn : std::uint8_t { None, Hour, Date, Weekday };

[[nodiscard]] std::string_view op_text(CompareOp op) noexcept;
[[nodiscard]] CompareOp negate(CompareOp op) noexcept;
[[nodiscard]] CompareOp flip(CompareOp op) noexcept;  // a < b  <=>  b > a
[[nodiscard]] std::string_view agg_name(AggFn fn) noexcept;
[[nodiscard]] std::string_view scalar_name(ScalarFn fn) noexcept;

/// A literal as written in SQL; typing happens in the binder.
struct Literal {
    enum class Kind : std::uint8_t { Null, Integer, Decimal, String } kind = Kind::Null;
    std::int64_t integer = 0;
    double decimal = 0;
    std::string text;
};

/// A column reference, optionally wrapped in one scalar function.
struct ScalarRef {
    ScalarFn fn = ScalarFn::None;
    std::string column;
    std::size_t position = 0;
    [[nodiscard]] std::string to_string() const;
    bool operator==(const ScalarRef& o) const;
};

struct Predicate;
using PredicatePtr = std::unique_ptr<Predicate>;

struct Predicate {
    enum class Kind : std::uint8_t { And, Or, Not, Compare, Between, In, IsNull } kind;
    std::vector<PredicatePtr> children;  // And / Or / Not
    ScalarRef operand;                   // leaves
    CompareOp op = CompareOp::Eq;
    std::vector<Literal> literals;  // Compare: 1, Between: 2, In: n
    bool negated = false;           // NOT BETWEEN, NOT IN, IS NOT NULL
};

struct SelectItem {
    bool star = false;
    std::optional<AggFn> agg;
    ScalarRef scalar;  // argument (unused for COUNT(*) and *)
    std::string alias;
    [[nodiscard]] std::string label() const;
};

struct OrderItem {
    std::optional<std::size_t> ordinal;  // ORDER BY 2
    std::string name;                    // alias or rendered item text
    bool descending = false;
};

struct Query {
    bool explain = false;
    std::vector<SelectItem> items;
    std::string table;
    PredicatePtr where;
    std::vector<ScalarRef> group_by;
    std::vector<OrderItem> order_by;
    std::optional<std::size_t> limit;
};

/// Parses one statement; a trailing semicolon is allowed.
[[nodiscard]] Query parse_sql(std::string_view sql);

}  // namespace cdrq
