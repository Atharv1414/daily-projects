#include "cdrq/naive.hpp"

#include <algorithm>
#include <map>
#include <set>

namespace cdrq {

namespace {

enum class Truth : std::uint8_t { False, True, Unknown };

struct ValueLess {
    bool operator()(const Value& a, const Value& b) const { return compare_values(a, b) < 0; }
};
struct RowLess {
    bool operator()(const std::vector<Value>& a, const std::vector<Value>& b) const {
        return std::lexicographical_compare(a.begin(), a.end(), b.begin(), b.end(), ValueLess{});
    }
};

class Naive {
  public:
    Naive(const Table& table, const Query& q) : table_(table), q_(q) {}

    std::size_t column(const ScalarRef& ref) const {
        const auto idx = table_.schema().find(ref.column);
        if (!idx) {
            throw QueryError("unknown column '" + ref.column + "'");
        }
        return *idx;
    }

    Value scalar(const ScalarRef& ref, std::size_t seg, std::size_t row) const {
        Value v = table_.cell(seg, column(ref), row);
        if (ref.fn != ScalarFn::None && !is_null(v)) {
            v = apply_scalar(ref.fn, std::get<std::int64_t>(v));
        }
        return v;
    }

    Value literal(const Literal& l, const ScalarRef& ref) const {
        switch (l.kind) {
            case Literal::Kind::Null:
                return std::monostate{};
            case Literal::Kind::Integer:
                return l.integer;
            case Literal::Kind::Decimal:
                return l.decimal;
            case Literal::Kind::String: {
                const ColumnType t = table_.schema().at(column(ref)).type;
                if (t == ColumnType::Timestamp) {
                    const auto ts = parse_timestamp(l.text);
                    if (!ts) {
                        throw QueryError("bad timestamp");
                    }
                    return ref.fn == ScalarFn::Date ? floor_div(*ts, 86400) : *ts;
                }
                return l.text;
            }
        }
        return std::monostate{};
    }

    static Truth compare(const Value& a, CompareOp op, const Value& b) {
        if (is_null(a) || is_null(b)) {
            return Truth::Unknown;
        }
        const int c = compare_values(a, b);
        bool r = false;
        switch (op) {
            case CompareOp::Eq:
                r = c == 0;
                break;
            case CompareOp::Ne:
                r = c != 0;
                break;
            case CompareOp::Lt:
                r = c < 0;
                break;
            case CompareOp::Le:
                r = c <= 0;
                break;
            case CompareOp::Gt:
                r = c > 0;
                break;
            case CompareOp::Ge:
                r = c >= 0;
                break;
        }
        return r ? Truth::True : Truth::False;
    }

    static Truth negate_truth(Truth t) {
        return t == Truth::Unknown ? t : (t == Truth::True ? Truth::False : Truth::True);
    }

    Truth eval(const Predicate& p, std::size_t seg, std::size_t row) const {
        switch (p.kind) {
            case Predicate::Kind::Not:
                return negate_truth(eval(*p.children[0], seg, row));
            case Predicate::Kind::And: {
                Truth r = Truth::True;
                for (const auto& c : p.children) {
                    const Truth t = eval(*c, seg, row);
                    if (t == Truth::False) {
                        return Truth::False;
                    }
                    if (t == Truth::Unknown) {
                        r = Truth::Unknown;
                    }
                }
                return r;
            }
            case Predicate::Kind::Or: {
                Truth r = Truth::False;
                for (const auto& c : p.children) {
                    const Truth t = eval(*c, seg, row);
                    if (t == Truth::True) {
                        return Truth::True;
                    }
                    if (t == Truth::Unknown) {
                        r = Truth::Unknown;
                    }
                }
                return r;
            }
            case Predicate::Kind::IsNull: {
                const bool null = is_null(scalar(p.operand, seg, row));
                return null != p.negated ? Truth::True : Truth::False;
            }
            case Predicate::Kind::Compare:
                return compare(scalar(p.operand, seg, row), p.op,
                               literal(p.literals[0], p.operand));
            case Predicate::Kind::Between: {
                const Value v = scalar(p.operand, seg, row);
                const Truth lo = compare(v, CompareOp::Ge, literal(p.literals[0], p.operand));
                const Truth hi = compare(v, CompareOp::Le, literal(p.literals[1], p.operand));
                Truth t = Truth::True;
                if (lo == Truth::False || hi == Truth::False) {
                    t = Truth::False;
                } else if (lo == Truth::Unknown || hi == Truth::Unknown) {
                    t = Truth::Unknown;
                }
                return p.negated ? negate_truth(t) : t;
            }
            case Predicate::Kind::In: {
                const Value v = scalar(p.operand, seg, row);
                Truth t = Truth::False;
                for (const Literal& l : p.literals) {
                    const Truth e = compare(v, CompareOp::Eq, literal(l, p.operand));
                    if (e == Truth::True) {
                        t = Truth::True;
                        break;
                    }
                    if (e == Truth::Unknown) {
                        t = Truth::Unknown;
                    }
                }
                return p.negated ? negate_truth(t) : t;
            }
        }
        return Truth::Unknown;
    }

    struct Acc {
        std::int64_t count = 0;
        double sum = 0;
        std::int64_t isum = 0;
        Value min;
        Value max;
        std::set<Value, ValueLess> distinct;
    };

    ResultSet run() {
        ResultSet out;
        const bool aggregate = !q_.group_by.empty() ||
                               std::any_of(q_.items.begin(), q_.items.end(),
                                           [](const SelectItem& i) { return i.agg.has_value(); });
        for (const SelectItem& i : q_.items) {
            if (i.star) {
                for (const ColumnDef& c : table_.schema().columns()) {
                    out.columns.push_back(c.name);
                    out.types.push_back(c.type);
                }
            } else {
                out.columns.push_back(i.label());
                out.types.push_back(ColumnType::Int64);
            }
        }
        std::map<std::vector<Value>, std::vector<Acc>, RowLess> groups;
        if (aggregate && q_.group_by.empty()) {
            groups[{}].resize(q_.items.size());
        }
        for (std::size_t s = 0; s < table_.segments().size(); ++s) {
            for (std::size_t r = 0; r < table_.segments()[s].rows; ++r) {
                if (q_.where && eval(*q_.where, s, r) != Truth::True) {
                    continue;
                }
                if (!aggregate) {
                    std::vector<Value> row;
                    for (const SelectItem& i : q_.items) {
                        if (i.star) {
                            for (std::size_t c = 0; c < table_.schema().size(); ++c) {
                                row.push_back(table_.cell(s, c, r));
                            }
                        } else {
                            row.push_back(scalar(i.scalar, s, r));
                        }
                    }
                    out.rows.push_back(std::move(row));
                    continue;
                }
                std::vector<Value> key;
                for (const ScalarRef& g : q_.group_by) {
                    key.push_back(scalar(g, s, r));
                }
                auto& accs = groups[key];
                accs.resize(q_.items.size());
                for (std::size_t i = 0; i < q_.items.size(); ++i) {
                    accumulate(q_.items[i], accs[i], s, r);
                }
            }
        }
        if (aggregate) {
            for (auto& [key, accs] : groups) {
                std::vector<Value> row;
                for (std::size_t i = 0; i < q_.items.size(); ++i) {
                    const SelectItem& item = q_.items[i];
                    if (!item.agg) {
                        const auto it =
                            std::find(q_.group_by.begin(), q_.group_by.end(), item.scalar);
                        row.push_back(key[static_cast<std::size_t>(it - q_.group_by.begin())]);
                    } else {
                        row.push_back(finish(item, accs[i]));
                    }
                }
                out.rows.push_back(std::move(row));
            }
        }
        return out;
    }

    void accumulate(const SelectItem& item, Acc& acc, std::size_t s, std::size_t r) const {
        if (!item.agg) {
            return;
        }
        if (*item.agg == AggFn::CountStar) {
            ++acc.count;
            return;
        }
        const Value v = scalar(item.scalar, s, r);
        if (is_null(v)) {
            return;
        }
        ++acc.count;
        if (const auto* i = std::get_if<std::int64_t>(&v)) {
            acc.isum += *i;
            acc.sum += static_cast<double>(*i);
        } else if (const auto* d = std::get_if<double>(&v)) {
            acc.sum += *d;
        }
        if (is_null(acc.min) || compare_values(v, acc.min) < 0) {
            acc.min = v;
        }
        if (is_null(acc.max) || compare_values(v, acc.max) > 0) {
            acc.max = v;
        }
        if (*item.agg == AggFn::CountDistinct) {
            acc.distinct.insert(v);
        }
    }

    Value finish(const SelectItem& item, const Acc& acc) const {
        const bool is_float = *item.agg != AggFn::CountStar &&
                              table_.schema().at(column(item.scalar)).type == ColumnType::Float64;
        switch (*item.agg) {
            case AggFn::CountStar:
            case AggFn::Count:
                return acc.count;
            case AggFn::CountDistinct:
                return static_cast<std::int64_t>(acc.distinct.size());
            case AggFn::Sum:
                if (acc.count == 0) {
                    return std::monostate{};
                }
                return is_float ? Value{acc.sum} : Value{acc.isum};
            case AggFn::Avg:
                if (acc.count == 0) {
                    return std::monostate{};
                }
                return acc.sum / static_cast<double>(acc.count);
            case AggFn::Min:
                return acc.min;
            case AggFn::Max:
                return acc.max;
        }
        return std::monostate{};
    }

  private:
    const Table& table_;
    const Query& q_;
};

}  // namespace

ResultSet execute_naive(const Table& table, std::string_view table_name, std::string_view sql) {
    const Query q = parse_sql(sql);
    // Reuse the binder purely for validation so both engines reject the same queries.
    const BoundQuery bound = bind_query(q, table, table_name);
    ResultSet out = Naive(table, q).run();
    out.types.clear();
    for (const OutputColumn& c : bound.outputs) {
        out.types.push_back(c.type);
    }
    // Apply ORDER BY / LIMIT with the same NULLS LAST rule.
    if (!bound.order.empty()) {
        std::stable_sort(out.rows.begin(), out.rows.end(),
                         [&](const std::vector<Value>& a, const std::vector<Value>& b) {
                             for (const SortKey& k : bound.order) {
                                 const Value& x = a[k.output];
                                 const Value& y = b[k.output];
                                 if (is_null(x) != is_null(y)) {
                                     return is_null(y);
                                 }
                                 const int c = compare_values(x, y);
                                 if (c != 0) {
                                     return k.descending ? c > 0 : c < 0;
                                 }
                             }
                             return false;
                         });
    }
    if (bound.limit && out.rows.size() > *bound.limit) {
        out.rows.resize(*bound.limit);
    }
    return out;
}

}  // namespace cdrq
