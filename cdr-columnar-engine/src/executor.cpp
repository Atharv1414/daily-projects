#include "cdrq/executor.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <memory>
#include <thread>

#include "cdrq/aggregate.hpp"

namespace cdrq {

namespace {

struct ScanPlan {
    std::vector<std::size_t> segments;  // segments that must be read
    std::vector<Tri> verdict;           // per segment in `segments`
    std::size_t pruned = 0;
    std::size_t full = 0;
};

ScanPlan plan_scan(const Table& table, const BoundQuery& q, const ExecOptions& o) {
    ScanPlan plan;
    for (std::size_t s = 0; s < table.segments().size(); ++s) {
        const Tri t = o.use_zone_maps ? zone_check(q.filter, table.segments()[s]) : Tri::Maybe;
        if (t == Tri::False) {
            ++plan.pruned;
            continue;
        }
        plan.full += t == Tri::True ? 1U : 0U;
        plan.segments.push_back(s);
        plan.verdict.push_back(t);
    }
    return plan;
}

/// Produces the selection for one batch, skipping the filter when zone maps proved a match.
void select_batch(const BoundPredicate& filter, const Segment& seg, Tri verdict, std::size_t base,
                  std::size_t n, std::vector<std::uint32_t>& sel) {
    if (verdict == Tri::True) {
        sel.resize(n);
        for (std::size_t i = 0; i < n; ++i) {
            sel[i] = static_cast<std::uint32_t>(base + i);
        }
        return;
    }
    filter_batch(filter, seg, base, n, sel);
}

Value project(const Table& table, const BoundScalar& s, std::size_t seg, std::uint32_t row) {
    Value v = table.cell(seg, s.column, row);
    if (s.fn != ScalarFn::None && !is_null(v)) {
        v = apply_scalar(s.fn, std::get<std::int64_t>(v));
    }
    return v;
}

void sort_and_limit(std::vector<std::vector<Value>>& rows, const std::vector<SortKey>& order,
                    std::optional<std::size_t> limit) {
    if (!order.empty()) {
        const auto less = [&](const std::vector<Value>& a, const std::vector<Value>& b) {
            for (const SortKey& k : order) {
                const Value& x = a[k.output];
                const Value& y = b[k.output];
                if (is_null(x) || is_null(y)) {  // NULLs last in both directions
                    if (is_null(x) != is_null(y)) {
                        return is_null(y);
                    }
                    continue;
                }
                const int c = compare_values(x, y);
                if (c != 0) {
                    return k.descending ? c > 0 : c < 0;
                }
            }
            return false;
        };
        if (limit && *limit < rows.size()) {
            std::partial_sort(rows.begin(), rows.begin() + static_cast<std::ptrdiff_t>(*limit),
                              rows.end(), less);
        } else {
            std::stable_sort(rows.begin(), rows.end(), less);
        }
    }
    if (limit && rows.size() > *limit) {
        rows.resize(*limit);
    }
}

std::string build_plan(const Table& table, const BoundQuery& q, const ScanPlan& scan,
                       const std::string& strategy, unsigned threads) {
    std::string s = "Scan  segments=" + std::to_string(table.segments().size()) +
                    " rows=" + std::to_string(table.row_count()) + "\n";
    s += "  Filter:     " + describe(q.filter, table) + "\n";
    s += "  Zone maps:  " + std::to_string(scan.pruned) + " segment(s) skipped, " +
         std::to_string(scan.full) + " fully matching, " + std::to_string(scan.segments.size()) +
         " to read\n";
    s += "  Execution:  " + strategy + ", " + std::to_string(threads) + " thread(s)\n";
    if (!q.order.empty()) {
        s += "  Sort:      ";
        for (const SortKey& k : q.order) {
            s += " " + q.outputs[k.output].label + (k.descending ? " DESC" : " ASC");
        }
        s += "\n";
    }
    if (q.limit) {
        s += "  Limit:      " + std::to_string(*q.limit) + "\n";
    }
    return s;
}

}  // namespace

QueryResult execute(const Table& table, std::string_view table_name, std::string_view sql,
                    const ExecOptions& options) {
    const BoundQuery q = bind_query(parse_sql(sql), table, table_name);
    return execute_bound(table, q, options);
}

QueryResult execute_bound(const Table& table, const BoundQuery& q, const ExecOptions& options) {
    const auto start = std::chrono::steady_clock::now();
    QueryResult out;
    for (const OutputColumn& c : q.outputs) {
        out.result.columns.push_back(c.label);
        out.result.types.push_back(c.type);
    }
    const ScanPlan scan = plan_scan(table, q, options);
    ExecStats& st = out.stats;
    st.segments_total = table.segments().size();
    st.segments_pruned = scan.pruned;
    st.segments_full_match = scan.full;
    const std::size_t batch = std::max<std::size_t>(options.batch_rows, 1);

    if (!q.aggregate) {
        st.strategy = "projection";
        out.plan = build_plan(table, q, scan, st.strategy, 1);
        if (q.explain) {
            out.explain_only = true;
            return out;
        }
        auto& rows = out.result.rows;
        const bool early_exit = q.order.empty() && q.limit.has_value();
        std::vector<std::uint32_t> sel;
        for (std::size_t i = 0; i < scan.segments.size(); ++i) {
            const std::size_t s = scan.segments[i];
            const Segment& seg = table.segments()[s];
            for (std::size_t base = 0; base < seg.rows; base += batch) {
                if (early_exit && rows.size() >= *q.limit) {
                    break;
                }
                const std::size_t n = std::min(batch, seg.rows - base);
                select_batch(q.filter, seg, scan.verdict[i], base, n, sel);
                st.rows_scanned += n;
                st.rows_matched += sel.size();
                for (const std::uint32_t r : sel) {
                    std::vector<Value> row;
                    row.reserve(q.projections.size());
                    for (const BoundScalar& p : q.projections) {
                        row.push_back(project(table, p, s, r));
                    }
                    rows.push_back(std::move(row));
                }
            }
        }
        sort_and_limit(rows, q.order, q.limit);
        st.millis =
            std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start)
                .count();
        return out;
    }

    unsigned threads =
        options.threads != 0 ? options.threads : std::max(1U, std::thread::hardware_concurrency());
    threads = static_cast<unsigned>(
        std::max<std::size_t>(1, std::min<std::size_t>(threads, scan.segments.size())));
    st.threads = threads;

    std::vector<std::unique_ptr<GroupTable>> locals;
    for (unsigned t = 0; t < threads; ++t) {
        locals.push_back(std::make_unique<GroupTable>(q, table, options.dense_group_limit));
    }
    st.strategy = locals[0]->describe();
    out.plan = build_plan(table, q, scan, st.strategy, threads);
    if (q.explain) {
        out.explain_only = true;
        return out;
    }

    // Morsel-driven parallelism: workers pull whole segments from a shared counter, so a
    // thread that lands on cheap (mostly filtered) segments simply takes more of them.
    std::atomic<std::size_t> next{0};
    std::vector<std::size_t> scanned(threads, 0);
    std::vector<std::size_t> matched(threads, 0);
    const auto work = [&](unsigned t) {
        std::vector<std::uint32_t> sel;
        GroupTable& gt = *locals[t];
        for (std::size_t i = next.fetch_add(1); i < scan.segments.size(); i = next.fetch_add(1)) {
            const Segment& seg = table.segments()[scan.segments[i]];
            for (std::size_t base = 0; base < seg.rows; base += batch) {
                const std::size_t n = std::min(batch, seg.rows - base);
                select_batch(q.filter, seg, scan.verdict[i], base, n, sel);
                scanned[t] += n;
                matched[t] += sel.size();
                if (!sel.empty()) {
                    gt.consume(seg, sel);
                }
            }
        }
    };
    if (threads == 1) {
        work(0);
    } else {
        std::vector<std::jthread> pool;
        pool.reserve(threads);
        for (unsigned t = 0; t < threads; ++t) {
            pool.emplace_back(work, t);
        }
    }  // jthreads join here
    for (unsigned t = 0; t < threads; ++t) {
        st.rows_scanned += scanned[t];
        st.rows_matched += matched[t];
        if (t > 0) {
            locals[0]->merge(*locals[t]);
        }
    }
    st.groups = locals[0]->groups();

    // Map [keys..., aggregates...] onto the SELECT list order.
    const std::size_t nkeys = q.keys.size();
    for (std::vector<Value>& raw : locals[0]->finish()) {
        std::vector<Value> row;
        row.reserve(q.outputs.size());
        for (const OutputColumn& c : q.outputs) {
            row.push_back(c.source == OutputColumn::Source::Key ? raw[c.index]
                                                                : raw[nkeys + c.index]);
        }
        out.result.rows.push_back(std::move(row));
    }
    sort_and_limit(out.result.rows, q.order, q.limit);
    st.millis =
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
    return out;
}

}  // namespace cdrq
