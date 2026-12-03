// Selection-vector filter kernels. Each leaf narrows `sel` in place with a branch-free
// loop; AND chains leaves (each sees fewer rows), OR unions the children's selections.
#include <algorithm>
#include <iterator>

#include "cdrq/executor.hpp"

namespace cdrq {

namespace {

using Kind = BoundPredicate::Kind;
using Sel = std::vector<std::uint32_t>;

/// Keeps the rows for which `keep(row)` holds; writes unconditionally, advances on match.
template <class Keep>
void narrow(Sel& sel, Keep keep) {
    std::size_t out = 0;
    for (const std::uint32_t row : sel) {
        sel[out] = row;
        out += keep(row) ? 1U : 0U;
    }
    sel.resize(out);
}

template <class T, class Get>
void compare_kernel(Sel& sel, const std::uint8_t* valid, CompareOp op, T v, Get get) {
    switch (op) {
        case CompareOp::Eq:
            narrow(sel, [&](std::uint32_t r) { return (valid[r] != 0U) & (get(r) == v); });
            break;
        case CompareOp::Ne:
            narrow(sel, [&](std::uint32_t r) { return (valid[r] != 0U) & (get(r) != v); });
            break;
        case CompareOp::Lt:
            narrow(sel, [&](std::uint32_t r) { return (valid[r] != 0U) & (get(r) < v); });
            break;
        case CompareOp::Le:
            narrow(sel, [&](std::uint32_t r) { return (valid[r] != 0U) & (get(r) <= v); });
            break;
        case CompareOp::Gt:
            narrow(sel, [&](std::uint32_t r) { return (valid[r] != 0U) & (get(r) > v); });
            break;
        case CompareOp::Ge:
            narrow(sel, [&](std::uint32_t r) { return (valid[r] != 0U) & (get(r) >= v); });
            break;
    }
}

/// Calls `f(getter)` with an accessor specialised for the operand's scalar function, so the
/// function switch happens once per batch rather than once per row.
template <class F>
void with_int_getter(const BoundScalar& s, const ColumnChunk& c, F f) {
    const std::int64_t* data = c.ints.data();
    switch (s.fn) {
        case ScalarFn::None:
            f([data](std::uint32_t r) { return data[r]; });
            break;
        case ScalarFn::Hour:
            f([data](std::uint32_t r) { return apply_scalar(ScalarFn::Hour, data[r]); });
            break;
        case ScalarFn::Date:
            f([data](std::uint32_t r) { return apply_scalar(ScalarFn::Date, data[r]); });
            break;
        case ScalarFn::Weekday:
            f([data](std::uint32_t r) { return apply_scalar(ScalarFn::Weekday, data[r]); });
            break;
    }
}

void apply(const BoundPredicate& p, const Segment& seg, Sel& sel) {
    if (sel.empty()) {
        return;
    }
    switch (p.kind) {
        case Kind::True:
            return;
        case Kind::False:
            sel.clear();
            return;
        case Kind::And:
            for (const BoundPredicate& c : p.children) {
                apply(c, seg, sel);
            }
            return;
        case Kind::Or: {
            Sel result;
            Sel scratch;
            Sel merged;
            for (const BoundPredicate& c : p.children) {
                scratch = sel;
                apply(c, seg, scratch);
                merged.clear();
                std::set_union(result.begin(), result.end(), scratch.begin(), scratch.end(),
                               std::back_inserter(merged));
                result.swap(merged);
                if (result.size() == sel.size()) {
                    break;  // already everything
                }
            }
            sel.swap(result);
            return;
        }
        default:
            break;
    }

    const ColumnChunk& c = seg.columns.at(p.operand.column);
    const std::uint8_t* valid = c.valid.data();
    switch (p.kind) {
        case Kind::IsNull: {
            const std::uint8_t want = p.negated ? 1U : 0U;
            narrow(sel, [&](std::uint32_t r) { return valid[r] == want; });
            return;
        }
        case Kind::CompareInt:
            with_int_getter(p.operand, c, [&](auto get) {
                compare_kernel<std::int64_t>(sel, valid, p.op, p.lo_int, get);
            });
            return;
        case Kind::CompareDouble: {
            const double* d = c.doubles.data();
            compare_kernel<double>(sel, valid, p.op, p.lo_double,
                                   [d](std::uint32_t r) { return d[r]; });
            return;
        }
        case Kind::BetweenInt:
            with_int_getter(p.operand, c, [&](auto get) {
                const std::int64_t lo = p.lo_int;
                const std::int64_t hi = p.hi_int;
                const bool inside = !p.negated;
                narrow(sel, [&](std::uint32_t r) {
                    const std::int64_t v = get(r);
                    return (valid[r] != 0U) & (((v >= lo) & (v <= hi)) == inside);
                });
            });
            return;
        case Kind::BetweenDouble: {
            const double* d = c.doubles.data();
            const bool inside = !p.negated;
            narrow(sel, [&](std::uint32_t r) {
                return (valid[r] != 0U) &
                       (((d[r] >= p.lo_double) & (d[r] <= p.hi_double)) == inside);
            });
            return;
        }
        case Kind::InSet: {
            const bool want = !p.negated;
            if (p.operand.source_type == ColumnType::String) {
                const std::uint32_t* codes = c.codes.data();
                if (p.set.size() == 1) {
                    const auto code = static_cast<std::uint32_t>(p.set[0]);
                    narrow(sel, [&](std::uint32_t r) {
                        return (valid[r] != 0U) & ((codes[r] == code) == want);
                    });
                    return;
                }
                // Small sets: a bitmap over the codes in the set gives O(1) membership.
                const auto max_code = static_cast<std::size_t>(p.set.back());
                std::vector<std::uint8_t> member(max_code + 1, 0);
                for (const std::int64_t v : p.set) {
                    member[static_cast<std::size_t>(v)] = 1;
                }
                narrow(sel, [&](std::uint32_t r) {
                    const std::uint32_t code = codes[r];
                    const bool in = code <= max_code && member[code] != 0U;
                    return (valid[r] != 0U) & (in == want);
                });
                return;
            }
            with_int_getter(p.operand, c, [&](auto get) {
                narrow(sel, [&](std::uint32_t r) {
                    const bool in = std::binary_search(p.set.begin(), p.set.end(), get(r));
                    return (valid[r] != 0U) & (in == want);
                });
            });
            return;
        }
        default:
            return;
    }
}

}  // namespace

void filter_batch(const BoundPredicate& p, const Segment& segment, std::size_t base, std::size_t n,
                  std::vector<std::uint32_t>& sel) {
    sel.resize(n);
    for (std::size_t i = 0; i < n; ++i) {
        sel[i] = static_cast<std::uint32_t>(base + i);
    }
    apply(p, segment, sel);
}

}  // namespace cdrq
