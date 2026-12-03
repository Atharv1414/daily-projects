#include <algorithm>
#include <cctype>
#include <cmath>
#include <limits>

#include "cdrq/plan.hpp"

namespace cdrq {

namespace {

using Kind = BoundPredicate::Kind;

bool iequals(std::string_view a, std::string_view b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin(), [](char x, char y) {
               return std::tolower(static_cast<unsigned char>(x)) ==
                      std::tolower(static_cast<unsigned char>(y));
           });
}

BoundPredicate constant(bool value) {
    BoundPredicate p;
    p.kind = value ? Kind::True : Kind::False;
    return p;
}

class Binder {
  public:
    Binder(const Table& table) : table_(table) {}

    BoundScalar scalar(const ScalarRef& ref) const {
        const auto idx = table_.schema().find(ref.column);
        if (!idx) {
            std::string known;
            for (const ColumnDef& c : table_.schema().columns()) {
                known += (known.empty() ? "" : ", ") + c.name;
            }
            throw QueryError("unknown column '" + ref.column + "' (columns: " + known + ")",
                             ref.position);
        }
        BoundScalar s;
        s.column = *idx;
        s.fn = ref.fn;
        s.source_type = table_.schema().at(*idx).type;
        s.label = ref.to_string();
        if (ref.fn == ScalarFn::None) {
            s.out_type = s.source_type;
        } else {
            if (s.source_type != ColumnType::Timestamp) {
                throw QueryError(std::string(scalar_name(ref.fn)) +
                                     "() needs a TIMESTAMP column, '" + ref.column + "' is " +
                                     std::string(type_name(s.source_type)),
                                 ref.position);
            }
            s.out_type = ref.fn == ScalarFn::Date ? ColumnType::Date : ColumnType::Int64;
        }
        return s;
    }

    /// Converts a literal into the operand's integer domain.
    std::optional<std::int64_t> int_literal(const Literal& lit, const BoundScalar& s,
                                            std::size_t pos) const {
        switch (lit.kind) {
            case Literal::Kind::Integer:
                return lit.integer;
            case Literal::Kind::String: {
                if (s.out_type == ColumnType::Timestamp || s.out_type == ColumnType::Date) {
                    const auto ts = parse_timestamp(lit.text);
                    if (!ts) {
                        throw QueryError("'" + lit.text +
                                             "' is not a valid date/time (use YYYY-MM-DD "
                                             "[HH:MM[:SS]])",
                                         pos);
                    }
                    return s.out_type == ColumnType::Date ? floor_div(*ts, 86400) : *ts;
                }
                throw QueryError("cannot compare " + s.label + " (" +
                                     std::string(type_name(s.out_type)) + ") with a string",
                                 pos);
            }
            default:
                return std::nullopt;
        }
    }

    BoundPredicate predicate(const Predicate& p, bool negate_it) const {
        switch (p.kind) {
            case Predicate::Kind::Not:
                return predicate(*p.children.at(0), !negate_it);
            case Predicate::Kind::And:
            case Predicate::Kind::Or: {
                // De Morgan: NOT (a AND b) = NOT a OR NOT b
                const bool is_and = (p.kind == Predicate::Kind::And) != negate_it;
                BoundPredicate out;
                out.kind = is_and ? Kind::And : Kind::Or;
                for (const PredicatePtr& c : p.children) {
                    BoundPredicate child = predicate(*c, negate_it);
                    if (child.kind == out.kind) {  // flatten nested AND/OR
                        for (BoundPredicate& g : child.children) {
                            out.children.push_back(std::move(g));
                        }
                    } else {
                        out.children.push_back(std::move(child));
                    }
                }
                return simplify(std::move(out));
            }
            case Predicate::Kind::IsNull: {
                BoundPredicate out;
                out.kind = Kind::IsNull;
                out.operand = scalar(p.operand);
                out.negated = p.negated != negate_it;
                return out;
            }
            default:
                return leaf(p, negate_it);
        }
    }

  private:
    static BoundPredicate simplify(BoundPredicate p) {
        const bool is_and = p.kind == Kind::And;
        const Kind absorbing = is_and ? Kind::False : Kind::True;
        const Kind identity = is_and ? Kind::True : Kind::False;
        std::vector<BoundPredicate> kept;
        for (BoundPredicate& c : p.children) {
            if (c.kind == absorbing) {
                return constant(!is_and);
            }
            if (c.kind != identity) {
                kept.push_back(std::move(c));
            }
        }
        if (kept.empty()) {
            return constant(is_and);
        }
        if (kept.size() == 1) {
            return std::move(kept.front());
        }
        p.children = std::move(kept);
        return p;
    }

    static BoundPredicate not_null(const BoundScalar& s) {
        BoundPredicate out;
        out.kind = Kind::IsNull;
        out.operand = s;
        out.negated = true;
        return out;
    }

    BoundPredicate leaf(const Predicate& p, bool negate_it) const {
        const BoundScalar s = scalar(p.operand);
        const std::size_t pos = p.operand.position;
        const bool any_null =
            std::any_of(p.literals.begin(), p.literals.end(),
                        [](const Literal& l) { return l.kind == Literal::Kind::Null; });

        if (s.out_type == ColumnType::String) {
            return string_leaf(p, s, negate_it, any_null, pos);
        }
        if (p.kind == Predicate::Kind::In) {
            const bool neg = p.negated != negate_it;
            if (neg && any_null) {
                return constant(false);  // x NOT IN (.., NULL) is never true
            }
            BoundPredicate out;
            out.kind = Kind::InSet;
            out.operand = s;
            out.negated = neg;
            for (const Literal& l : p.literals) {
                if (l.kind == Literal::Kind::Null) {
                    continue;
                }
                if (s.out_type == ColumnType::Float64 || l.kind == Literal::Kind::Decimal) {
                    if (s.out_type == ColumnType::Float64) {
                        throw QueryError("IN on FLOAT64 columns is not supported; use BETWEEN",
                                         pos);
                    }
                    if (std::floor(l.decimal) != l.decimal) {
                        continue;  // an integer column never equals 2.5
                    }
                    out.set.push_back(static_cast<std::int64_t>(l.decimal));
                    continue;
                }
                out.set.push_back(*int_literal(l, s, pos));
            }
            std::sort(out.set.begin(), out.set.end());
            out.set.erase(std::unique(out.set.begin(), out.set.end()), out.set.end());
            if (out.set.empty()) {
                return neg ? not_null(s) : constant(false);
            }
            return out;
        }
        if (any_null) {
            return constant(false);  // comparisons with NULL are unknown, so never kept
        }
        if (p.kind == Predicate::Kind::Between) {
            BoundPredicate out;
            out.operand = s;
            out.negated = p.negated != negate_it;
            if (s.out_type == ColumnType::Float64) {
                out.kind = Kind::BetweenDouble;
                out.lo_double = as_double(p.literals[0], pos);
                out.hi_double = as_double(p.literals[1], pos);
            } else {
                out.kind = Kind::BetweenInt;
                // Round inwards for fractional bounds on integer columns.
                out.lo_int = int_bound(p.literals[0], s, pos, true);
                out.hi_int = int_bound(p.literals[1], s, pos, false);
            }
            return out;
        }
        // Compare
        const CompareOp op = negate_it ? negate(p.op) : p.op;
        const Literal& lit = p.literals.at(0);
        BoundPredicate out;
        out.operand = s;
        out.op = op;
        if (s.out_type == ColumnType::Float64) {
            out.kind = Kind::CompareDouble;
            out.lo_double = as_double(lit, pos);
            return out;
        }
        out.kind = Kind::CompareInt;
        if (lit.kind == Literal::Kind::Decimal) {
            const double v = lit.decimal;
            if (std::fabs(v) > 9.0e18) {
                throw QueryError("numeric literal out of range", pos);
            }
            if (std::floor(v) != v) {
                // Integer column against a fractional value: rewrite to an exact integer test.
                const auto fl = static_cast<std::int64_t>(std::floor(v));
                switch (op) {
                    case CompareOp::Eq:
                        return constant(false);
                    case CompareOp::Ne:
                        return not_null(s);
                    case CompareOp::Lt:
                    case CompareOp::Le:
                        out.op = CompareOp::Le;
                        break;
                    case CompareOp::Gt:
                    case CompareOp::Ge:
                        out.op = CompareOp::Gt;
                        break;
                }
                out.lo_int = fl;
                return out;
            }
            out.lo_int = static_cast<std::int64_t>(v);
            return out;
        }
        out.lo_int = *int_literal(lit, s, pos);
        return out;
    }

    BoundPredicate string_leaf(const Predicate& p, const BoundScalar& s, bool negate_it,
                               bool any_null, std::size_t pos) const {
        if (p.kind == Predicate::Kind::Between ||
            (p.kind == Predicate::Kind::Compare && p.op != CompareOp::Eq &&
             p.op != CompareOp::Ne)) {
            throw QueryError("string column '" + s.label +
                                 "' supports only =, !=, IN and IS NULL (strings are "
                                 "dictionary-encoded, not ordered)",
                             pos);
        }
        for (const Literal& l : p.literals) {
            if (l.kind != Literal::Kind::String && l.kind != Literal::Kind::Null) {
                throw QueryError("cannot compare string column '" + s.label + "' with a number",
                                 pos);
            }
        }
        bool neg = (p.kind == Predicate::Kind::In ? p.negated : p.op == CompareOp::Ne) != negate_it;
        if (any_null && (neg || p.kind == Predicate::Kind::Compare)) {
            return constant(false);
        }
        BoundPredicate out;
        out.kind = Kind::InSet;
        out.operand = s;
        out.negated = neg;
        const Dictionary& dict = table_.dictionary(s.column);
        for (const Literal& l : p.literals) {
            if (l.kind == Literal::Kind::String) {
                // Constant folding: a value absent from the dictionary can never match.
                if (const auto code = dict.find(l.text)) {
                    out.set.push_back(static_cast<std::int64_t>(*code));
                }
            }
        }
        std::sort(out.set.begin(), out.set.end());
        out.set.erase(std::unique(out.set.begin(), out.set.end()), out.set.end());
        if (out.set.empty()) {
            return neg ? not_null(s) : constant(false);
        }
        return out;
    }

    static double as_double(const Literal& l, std::size_t pos) {
        if (l.kind == Literal::Kind::Integer) {
            return static_cast<double>(l.integer);
        }
        if (l.kind == Literal::Kind::Decimal) {
            return l.decimal;
        }
        throw QueryError("expected a number", pos);
    }

    std::int64_t int_bound(const Literal& l, const BoundScalar& s, std::size_t pos,
                           bool lower) const {
        if (l.kind == Literal::Kind::Decimal) {
            const double v = lower ? std::ceil(l.decimal) : std::floor(l.decimal);
            if (std::fabs(v) > 9.0e18) {
                throw QueryError("numeric literal out of range", pos);
            }
            return static_cast<std::int64_t>(v);
        }
        return *int_literal(l, s, pos);
    }

    const Table& table_;
};

std::string literal_text(std::int64_t v, ColumnType t, const Table& table, std::size_t column) {
    if (t == ColumnType::String) {
        return "'" + table.dictionary(column).at(static_cast<std::uint32_t>(v)) + "'";
    }
    if (t == ColumnType::Timestamp || t == ColumnType::Date) {
        return "'" + format_value(Value{v}, t) + "'";
    }
    return std::to_string(v);
}

}  // namespace

BoundQuery bind_query(const Query& query, const Table& table, std::string_view table_name) {
    if (!iequals(query.table, table_name)) {
        throw QueryError("unknown table '" + query.table + "' (this engine serves '" +
                         std::string(table_name) + "')");
    }
    Binder binder(table);
    BoundQuery out;
    out.explain = query.explain;
    out.limit = query.limit;
    out.filter = query.where ? binder.predicate(*query.where, false) : constant(true);

    const bool has_agg = std::any_of(query.items.begin(), query.items.end(),
                                     [](const SelectItem& i) { return i.agg.has_value(); });
    out.aggregate = has_agg || !query.group_by.empty();
    if (query.group_by.size() > 8) {
        throw QueryError("at most 8 GROUP BY keys are supported");
    }
    for (const ScalarRef& g : query.group_by) {
        out.keys.push_back(binder.scalar(g));
    }

    for (const SelectItem& item : query.items) {
        if (item.star) {
            if (out.aggregate) {
                throw QueryError("SELECT * cannot be combined with GROUP BY or aggregates");
            }
            for (std::size_t c = 0; c < table.schema().size(); ++c) {
                const ColumnDef& def = table.schema().at(c);
                out.projections.push_back({c, ScalarFn::None, def.type, def.type, def.name});
                out.outputs.push_back({OutputColumn::Source::Projection, out.projections.size() - 1,
                                       def.name, def.type});
            }
            continue;
        }
        if (!item.agg) {
            const BoundScalar s = binder.scalar(item.scalar);
            if (out.aggregate) {
                const auto it =
                    std::find(query.group_by.begin(), query.group_by.end(), item.scalar);
                if (it == query.group_by.end()) {
                    throw QueryError("'" + item.scalar.to_string() +
                                         "' must appear in GROUP BY or be inside an aggregate",
                                     item.scalar.position);
                }
                const auto k = static_cast<std::size_t>(it - query.group_by.begin());
                out.outputs.push_back({OutputColumn::Source::Key, k, item.label(), s.out_type});
            } else {
                out.projections.push_back(s);
                out.outputs.push_back({OutputColumn::Source::Projection, out.projections.size() - 1,
                                       item.label(), s.out_type});
            }
            continue;
        }
        BoundAggregate agg;
        agg.fn = *item.agg;
        if (agg.fn != AggFn::CountStar) {
            agg.arg = binder.scalar(item.scalar);
        }
        const ColumnType at = agg.arg.out_type;
        switch (agg.fn) {
            case AggFn::CountStar:
            case AggFn::Count:
            case AggFn::CountDistinct:
                agg.out_type = ColumnType::Int64;
                break;
            case AggFn::Sum:
            case AggFn::Avg:
                if (at != ColumnType::Int64 && at != ColumnType::Float64) {
                    throw QueryError(std::string(agg_name(agg.fn)) + " needs a numeric column, '" +
                                         agg.arg.label + "' is " + std::string(type_name(at)),
                                     item.scalar.position);
                }
                agg.out_type = agg.fn == AggFn::Avg ? ColumnType::Float64 : at;
                break;
            case AggFn::Min:
            case AggFn::Max:
                if (at == ColumnType::String) {
                    throw QueryError("MIN/MAX are not supported on string columns",
                                     item.scalar.position);
                }
                agg.out_type = at;
                break;
        }
        out.aggregates.push_back(agg);
        out.outputs.push_back({OutputColumn::Source::Aggregate, out.aggregates.size() - 1,
                               item.label(), agg.out_type});
    }

    for (const OrderItem& o : query.order_by) {
        std::optional<std::size_t> idx;
        if (o.ordinal) {
            if (*o.ordinal > out.outputs.size()) {
                throw QueryError("ORDER BY " + std::to_string(*o.ordinal) + " is out of range");
            }
            idx = *o.ordinal - 1;
        } else {
            for (std::size_t i = 0; i < out.outputs.size() && !idx; ++i) {
                if (iequals(out.outputs[i].label, o.name)) {
                    idx = i;
                }
            }
            if (!idx) {
                throw QueryError("ORDER BY '" + o.name + "' must name a selected column");
            }
        }
        out.order.push_back({*idx, o.descending});
    }
    return out;
}

std::string describe(const BoundPredicate& p, const Table& table) {
    const std::string& name = p.operand.label;
    const ColumnType t = p.operand.out_type;
    const std::size_t col = p.operand.column;
    switch (p.kind) {
        case Kind::True:
            return "TRUE";
        case Kind::False:
            return "FALSE";
        case Kind::And:
        case Kind::Or: {
            std::string s = "(";
            for (std::size_t i = 0; i < p.children.size(); ++i) {
                s += (i ? (p.kind == Kind::And ? " AND " : " OR ") : "") +
                     describe(p.children[i], table);
            }
            return s + ")";
        }
        case Kind::CompareInt:
            return name + " " + std::string(op_text(p.op)) + " " +
                   literal_text(p.lo_int, t, table, col);
        case Kind::CompareDouble:
            return name + " " + std::string(op_text(p.op)) + " " + std::to_string(p.lo_double);
        case Kind::BetweenInt:
            return name + (p.negated ? " NOT" : "") + " BETWEEN " +
                   literal_text(p.lo_int, t, table, col) + " AND " +
                   literal_text(p.hi_int, t, table, col);
        case Kind::BetweenDouble:
            return name + (p.negated ? " NOT" : "") + " BETWEEN " + std::to_string(p.lo_double) +
                   " AND " + std::to_string(p.hi_double);
        case Kind::InSet: {
            std::string s = name + (p.negated ? " NOT IN {" : " IN {");
            for (std::size_t i = 0; i < p.set.size(); ++i) {
                s += (i ? ", " : "") + literal_text(p.set[i], t, table, col);
            }
            return s + "}";
        }
        case Kind::IsNull:
            return name + (p.negated ? " IS NOT NULL" : " IS NULL");
    }
    return "?";
}

}  // namespace cdrq
