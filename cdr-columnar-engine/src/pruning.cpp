// Zone-map evaluation. Each leaf answers "can any row in this segment match?" (False means
// skip the segment) and "must every row match?" (True means skip the filter work).
#include <algorithm>

#include "cdrq/plan.hpp"

namespace cdrq {

namespace {

using Kind = BoundPredicate::Kind;

template <class T>
Tri compare_range(CompareOp op, T mn, T mx, T v) {
    switch (op) {
        case CompareOp::Eq:
            if (v < mn || v > mx) {
                return Tri::False;
            }
            return mn == mx ? Tri::True : Tri::Maybe;
        case CompareOp::Ne:
            if (mn == mx && mn == v) {
                return Tri::False;
            }
            return (v < mn || v > mx) ? Tri::True : Tri::Maybe;
        case CompareOp::Lt:
            return mn >= v ? Tri::False : (mx < v ? Tri::True : Tri::Maybe);
        case CompareOp::Le:
            return mn > v ? Tri::False : (mx <= v ? Tri::True : Tri::Maybe);
        case CompareOp::Gt:
            return mx <= v ? Tri::False : (mn > v ? Tri::True : Tri::Maybe);
        case CompareOp::Ge:
            return mx < v ? Tri::False : (mn >= v ? Tri::True : Tri::Maybe);
    }
    return Tri::Maybe;
}

template <class T>
Tri between_range(T lo, T hi, T mn, T mx, bool negated) {
    const bool none_inside = mx < lo || mn > hi;
    const bool all_inside = mn >= lo && mx <= hi;
    if (negated) {
        return all_inside ? Tri::False : (none_inside ? Tri::True : Tri::Maybe);
    }
    return none_inside ? Tri::False : (all_inside ? Tri::True : Tri::Maybe);
}

/// A value-level answer only covers non-null rows: nulls never satisfy a comparison.
Tri with_nulls(Tri t, const ZoneMap& z) {
    if (t == Tri::True && z.null_count > 0) {
        return Tri::Maybe;
    }
    return t;
}

}  // namespace

Tri zone_check(const BoundPredicate& p, const Segment& segment) {
    switch (p.kind) {
        case Kind::True:
            return Tri::True;
        case Kind::False:
            return Tri::False;
        case Kind::And: {
            Tri result = Tri::True;
            for (const BoundPredicate& c : p.children) {
                const Tri t = zone_check(c, segment);
                if (t == Tri::False) {
                    return Tri::False;
                }
                if (t == Tri::Maybe) {
                    result = Tri::Maybe;
                }
            }
            return result;
        }
        case Kind::Or: {
            Tri result = Tri::False;
            for (const BoundPredicate& c : p.children) {
                const Tri t = zone_check(c, segment);
                if (t == Tri::True) {
                    return Tri::True;
                }
                if (t == Tri::Maybe) {
                    result = Tri::Maybe;
                }
            }
            return result;
        }
        default:
            break;
    }

    const ZoneMap& z = segment.columns.at(p.operand.column).zone;
    if (p.kind == Kind::IsNull) {
        if (p.negated) {
            return z.null_count == 0 ? Tri::True : (z.all_null() ? Tri::False : Tri::Maybe);
        }
        return z.null_count == 0 ? Tri::False : (z.all_null() ? Tri::True : Tri::Maybe);
    }
    if (!z.has_values()) {
        return Tri::False;
    }
    // Monotone functions keep min/max meaningful; DATE is monotone, HOUR/WEEKDAY are not.
    const ScalarFn fn = p.operand.fn;
    if (fn != ScalarFn::None && fn != ScalarFn::Date) {
        return Tri::Maybe;
    }
    const std::int64_t mn = apply_scalar(fn, z.min_int);
    const std::int64_t mx = apply_scalar(fn, z.max_int);

    switch (p.kind) {
        case Kind::CompareInt:
            return with_nulls(compare_range(p.op, mn, mx, p.lo_int), z);
        case Kind::CompareDouble:
            return with_nulls(compare_range(p.op, z.min_double, z.max_double, p.lo_double), z);
        case Kind::BetweenInt:
            return with_nulls(between_range(p.lo_int, p.hi_int, mn, mx, p.negated), z);
        case Kind::BetweenDouble:
            return with_nulls(
                between_range(p.lo_double, p.hi_double, z.min_double, z.max_double, p.negated), z);
        case Kind::InSet: {
            if (p.operand.source_type == ColumnType::String) {
                if (!z.codes_complete) {
                    return Tri::Maybe;
                }
                std::size_t hits = 0;
                for (const std::uint32_t code : z.codes) {
                    hits += std::binary_search(p.set.begin(), p.set.end(),
                                               static_cast<std::int64_t>(code))
                                ? 1U
                                : 0U;
                }
                const bool none = hits == 0;
                const bool all = hits == z.codes.size();
                if (p.negated) {
                    return with_nulls(all ? Tri::False : (none ? Tri::True : Tri::Maybe), z);
                }
                return with_nulls(none ? Tri::False : (all ? Tri::True : Tri::Maybe), z);
            }
            const auto lo = std::lower_bound(p.set.begin(), p.set.end(), mn);
            const bool none = lo == p.set.end() || *lo > mx;
            const bool all = mn == mx && !none;
            if (p.negated) {
                return with_nulls(all ? Tri::False : (none ? Tri::True : Tri::Maybe), z);
            }
            return with_nulls(none ? Tri::False : (all ? Tri::True : Tri::Maybe), z);
        }
        default:
            return Tri::Maybe;
    }
}

}  // namespace cdrq
