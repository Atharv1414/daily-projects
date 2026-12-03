#include <cctype>

#include "cdrq/sql.hpp"

namespace cdrq {

std::string_view op_text(CompareOp op) noexcept {
    switch (op) {
        case CompareOp::Eq:
            return "=";
        case CompareOp::Ne:
            return "!=";
        case CompareOp::Lt:
            return "<";
        case CompareOp::Le:
            return "<=";
        case CompareOp::Gt:
            return ">";
        case CompareOp::Ge:
            return ">=";
    }
    return "?";
}

CompareOp negate(CompareOp op) noexcept {
    switch (op) {
        case CompareOp::Eq:
            return CompareOp::Ne;
        case CompareOp::Ne:
            return CompareOp::Eq;
        case CompareOp::Lt:
            return CompareOp::Ge;
        case CompareOp::Le:
            return CompareOp::Gt;
        case CompareOp::Gt:
            return CompareOp::Le;
        case CompareOp::Ge:
            return CompareOp::Lt;
    }
    return op;
}

CompareOp flip(CompareOp op) noexcept {
    switch (op) {
        case CompareOp::Lt:
            return CompareOp::Gt;
        case CompareOp::Le:
            return CompareOp::Ge;
        case CompareOp::Gt:
            return CompareOp::Lt;
        case CompareOp::Ge:
            return CompareOp::Le;
        default:
            return op;
    }
}

std::string_view agg_name(AggFn fn) noexcept {
    switch (fn) {
        case AggFn::Count:
        case AggFn::CountStar:
        case AggFn::CountDistinct:
            return "COUNT";
        case AggFn::Sum:
            return "SUM";
        case AggFn::Avg:
            return "AVG";
        case AggFn::Min:
            return "MIN";
        case AggFn::Max:
            return "MAX";
    }
    return "?";
}

std::string_view scalar_name(ScalarFn fn) noexcept {
    switch (fn) {
        case ScalarFn::None:
            return "";
        case ScalarFn::Hour:
            return "HOUR";
        case ScalarFn::Date:
            return "DATE";
        case ScalarFn::Weekday:
            return "WEEKDAY";
    }
    return "?";
}

std::string ScalarRef::to_string() const {
    if (fn == ScalarFn::None) {
        return column;
    }
    return std::string(scalar_name(fn)) + "(" + column + ")";
}

bool ScalarRef::operator==(const ScalarRef& o) const {
    if (fn != o.fn || column.size() != o.column.size()) {
        return false;
    }
    for (std::size_t i = 0; i < column.size(); ++i) {
        if (std::tolower(static_cast<unsigned char>(column[i])) !=
            std::tolower(static_cast<unsigned char>(o.column[i]))) {
            return false;
        }
    }
    return true;
}

std::string SelectItem::label() const {
    if (!alias.empty()) {
        return alias;
    }
    if (star) {
        return "*";
    }
    if (!agg) {
        return scalar.to_string();
    }
    switch (*agg) {
        case AggFn::CountStar:
            return "COUNT(*)";
        case AggFn::CountDistinct:
            return "COUNT(DISTINCT " + scalar.to_string() + ")";
        default:
            return std::string(agg_name(*agg)) + "(" + scalar.to_string() + ")";
    }
}

namespace {

class Parser {
  public:
    explicit Parser(std::vector<Token> tokens) : tokens_(std::move(tokens)) {}

    Query parse() {
        Query q;
        q.explain = accept_keyword("EXPLAIN");
        expect_keyword("SELECT");
        do {
            q.items.push_back(select_item());
        } while (accept_symbol(","));
        expect_keyword("FROM");
        q.table = expect(TokenKind::Identifier, "table name").text;
        if (accept_keyword("WHERE")) {
            q.where = or_expr();
        }
        if (accept_keyword("GROUP")) {
            expect_keyword("BY");
            do {
                q.group_by.push_back(scalar());
            } while (accept_symbol(","));
        }
        if (accept_keyword("ORDER")) {
            expect_keyword("BY");
            do {
                q.order_by.push_back(order_item());
            } while (accept_symbol(","));
        }
        if (accept_keyword("LIMIT")) {
            const Token& t = expect(TokenKind::Integer, "row count after LIMIT");
            const auto n = parse_int(t.text);
            if (!n || *n < 0) {
                throw QueryError("LIMIT must be a non-negative integer", t.position);
            }
            q.limit = static_cast<std::size_t>(*n);
        }
        accept_symbol(";");
        if (peek().kind != TokenKind::End) {
            throw QueryError("unexpected '" + peek().text + "' after end of query",
                             peek().position);
        }
        return q;
    }

  private:
    const Token& peek() const { return tokens_[pos_]; }
    const Token& advance() { return tokens_[pos_ < tokens_.size() - 1 ? pos_++ : pos_]; }

    bool accept_keyword(std::string_view kw) {
        if (peek().kind == TokenKind::Keyword && peek().text == kw) {
            advance();
            return true;
        }
        return false;
    }
    bool accept_symbol(std::string_view s) {
        if (peek().kind == TokenKind::Symbol && peek().text == s) {
            advance();
            return true;
        }
        return false;
    }
    [[noreturn]] void fail(std::string_view expected) const {
        const std::string found =
            peek().kind == TokenKind::End ? "end of query" : "'" + peek().text + "'";
        throw QueryError("expected " + std::string(expected) + " but found " + found,
                         peek().position);
    }
    void expect_keyword(std::string_view kw) {
        if (!accept_keyword(kw)) {
            fail(kw);
        }
    }
    void expect_symbol(std::string_view s) {
        if (!accept_symbol(s)) {
            fail("'" + std::string(s) + "'");
        }
    }
    const Token& expect(TokenKind kind, std::string_view what) {
        if (peek().kind != kind) {
            fail(what);
        }
        return advance();
    }

    ScalarRef scalar() {
        ScalarRef ref;
        ref.position = peek().position;
        if (peek().kind == TokenKind::Keyword &&
            (peek().text == "HOUR" || peek().text == "DATE" || peek().text == "WEEKDAY")) {
            const std::string fn = advance().text;
            ref.fn = fn == "HOUR"   ? ScalarFn::Hour
                     : fn == "DATE" ? ScalarFn::Date
                                    : ScalarFn::Weekday;
            expect_symbol("(");
            ref.column = expect(TokenKind::Identifier, "column name").text;
            expect_symbol(")");
            return ref;
        }
        ref.column = expect(TokenKind::Identifier, "column name").text;
        return ref;
    }

    SelectItem select_item() {
        SelectItem item;
        if (accept_symbol("*")) {
            item.star = true;
            return item;
        }
        const Token& t = peek();
        if (t.kind == TokenKind::Keyword &&
            (t.text == "COUNT" || t.text == "SUM" || t.text == "AVG" || t.text == "MIN" ||
             t.text == "MAX")) {
            const std::string fn = advance().text;
            expect_symbol("(");
            if (fn == "COUNT" && accept_symbol("*")) {
                item.agg = AggFn::CountStar;
            } else {
                const bool distinct = accept_keyword("DISTINCT");
                if (distinct && fn != "COUNT") {
                    throw QueryError("DISTINCT is only supported inside COUNT", t.position);
                }
                item.scalar = scalar();
                item.agg = fn == "COUNT" ? (distinct ? AggFn::CountDistinct : AggFn::Count)
                           : fn == "SUM" ? AggFn::Sum
                           : fn == "AVG" ? AggFn::Avg
                           : fn == "MIN" ? AggFn::Min
                                         : AggFn::Max;
            }
            expect_symbol(")");
        } else {
            item.scalar = scalar();
        }
        if (accept_keyword("AS")) {
            item.alias = expect(TokenKind::Identifier, "alias").text;
        }
        return item;
    }

    OrderItem order_item() {
        OrderItem o;
        if (peek().kind == TokenKind::Integer) {
            const Token& t = advance();
            const auto n = parse_int(t.text);
            if (!n || *n < 1) {
                throw QueryError("ORDER BY ordinal must be 1 or more", t.position);
            }
            o.ordinal = static_cast<std::size_t>(*n);
        } else {
            o.name = select_item().label();
        }
        if (accept_keyword("DESC")) {
            o.descending = true;
        } else {
            accept_keyword("ASC");
        }
        return o;
    }

    Literal literal() {
        const Token& t = peek();
        Literal lit;
        switch (t.kind) {
            case TokenKind::Integer: {
                const auto v = parse_int(t.text);
                if (!v) {
                    throw QueryError("integer literal out of range", t.position);
                }
                lit.kind = Literal::Kind::Integer;
                lit.integer = *v;
                break;
            }
            case TokenKind::Decimal:
                lit.kind = Literal::Kind::Decimal;
                lit.decimal = parse_double(t.text).value_or(0.0);
                break;
            case TokenKind::String:
                lit.kind = Literal::Kind::String;
                lit.text = t.text;
                break;
            default:
                if (t.kind == TokenKind::Keyword && t.text == "NULL") {
                    lit.kind = Literal::Kind::Null;
                    break;
                }
                fail("a literal value");
        }
        lit.text = lit.kind == Literal::Kind::String ? lit.text : t.text;
        advance();
        return lit;
    }

    PredicatePtr or_expr() {
        PredicatePtr left = and_expr();
        while (accept_keyword("OR")) {
            auto node =
                std::make_unique<Predicate>(Predicate{Predicate::Kind::Or, {}, {}, {}, {}, false});
            node->children.push_back(std::move(left));
            node->children.push_back(and_expr());
            left = std::move(node);
        }
        return left;
    }

    PredicatePtr and_expr() {
        PredicatePtr left = not_expr();
        while (accept_keyword("AND")) {
            auto node =
                std::make_unique<Predicate>(Predicate{Predicate::Kind::And, {}, {}, {}, {}, false});
            node->children.push_back(std::move(left));
            node->children.push_back(not_expr());
            left = std::move(node);
        }
        return left;
    }

    PredicatePtr not_expr() {
        if (accept_keyword("NOT")) {
            auto node =
                std::make_unique<Predicate>(Predicate{Predicate::Kind::Not, {}, {}, {}, {}, false});
            node->children.push_back(not_expr());
            return node;
        }
        if (accept_symbol("(")) {
            PredicatePtr inner = or_expr();
            expect_symbol(")");
            return inner;
        }
        return leaf();
    }

    PredicatePtr leaf() {
        auto node =
            std::make_unique<Predicate>(Predicate{Predicate::Kind::Compare, {}, {}, {}, {}, false});
        const bool literal_first = peek().kind == TokenKind::Integer ||
                                   peek().kind == TokenKind::Decimal ||
                                   peek().kind == TokenKind::String;
        if (literal_first) {  // 10 < duration_s
            node->literals.push_back(literal());
            node->op = flip(comparison_op());
            node->operand = scalar();
            return node;
        }
        node->operand = scalar();
        if (accept_keyword("IS")) {
            node->kind = Predicate::Kind::IsNull;
            node->negated = accept_keyword("NOT");
            expect_keyword("NULL");
            return node;
        }
        const bool negated = accept_keyword("NOT");
        if (accept_keyword("BETWEEN")) {
            node->kind = Predicate::Kind::Between;
            node->negated = negated;
            node->literals.push_back(literal());
            expect_keyword("AND");
            node->literals.push_back(literal());
            return node;
        }
        if (accept_keyword("IN")) {
            node->kind = Predicate::Kind::In;
            node->negated = negated;
            expect_symbol("(");
            do {
                node->literals.push_back(literal());
            } while (accept_symbol(","));
            expect_symbol(")");
            return node;
        }
        if (negated) {
            fail("BETWEEN or IN after NOT");
        }
        node->op = comparison_op();
        node->literals.push_back(literal());
        return node;
    }

    CompareOp comparison_op() {
        const Token& t = peek();
        if (t.kind == TokenKind::Symbol) {
            const std::string& s = t.text;
            const std::optional<CompareOp> op = s == "="    ? std::optional(CompareOp::Eq)
                                                : s == "!=" ? std::optional(CompareOp::Ne)
                                                : s == "<"  ? std::optional(CompareOp::Lt)
                                                : s == "<=" ? std::optional(CompareOp::Le)
                                                : s == ">"  ? std::optional(CompareOp::Gt)
                                                : s == ">=" ? std::optional(CompareOp::Ge)
                                                            : std::nullopt;
            if (op) {
                advance();
                return *op;
            }
        }
        fail("a comparison operator");
    }

    std::vector<Token> tokens_;
    std::size_t pos_ = 0;
};

}  // namespace

Query parse_sql(std::string_view sql) { return Parser(tokenize(sql)).parse(); }

}  // namespace cdrq
