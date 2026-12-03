#include "cdrq/executor.hpp"

#include <gtest/gtest.h>

#include <sstream>

#include "cdrq/aggregate.hpp"
#include "cdrq/format.hpp"
#include "helpers.hpp"

using namespace cdrq;

namespace {

std::vector<std::vector<Value>> rows(const Table& t, const std::string& sql, unsigned threads = 1) {
    ExecOptions o;
    o.threads = threads;
    o.batch_rows = 3;  // tiny batches exercise batch boundaries
    return execute(t, "cdr", sql, o).result.rows;
}

std::vector<std::int64_t> ids(const Table& t, const std::string& cond) {
    std::vector<std::int64_t> out;
    for (const auto& r : rows(t, "SELECT id FROM cdr WHERE " + cond + " ORDER BY id")) {
        out.push_back(std::get<std::int64_t>(r[0]));
    }
    return out;
}

using Ids = std::vector<std::int64_t>;

}  // namespace

TEST(Filter, ComparisonsSkipNulls) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(ids(t, "secs > 50"), (Ids{1, 3}));
    EXPECT_EQ(ids(t, "secs != 60"), (Ids{3, 5}));  // NULL secs rows are not "!= 60"
    EXPECT_EQ(ids(t, "NOT secs = 60"), (Ids{3, 5}));
    EXPECT_EQ(ids(t, "secs IS NULL"), (Ids{2, 4, 6, 7, 8}));
}

TEST(Filter, StringsInSetsAndOr) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(ids(t, "region = 'Wales'"), (Ids{3, 4}));
    EXPECT_EQ(ids(t, "region NOT IN ('London', 'Wales')"), (Ids{5, 8}));  // NULL region excluded
    EXPECT_EQ(ids(t, "region = 'Wales' OR kind = 'data'"), (Ids{2, 3, 4, 6, 8}));
    EXPECT_EQ(ids(t, "(region = 'London' OR region = 'Scotland') AND kind = 'voice'"),
              (Ids{1, 5, 7}));
}

TEST(Filter, FloatsBetweenAndTimeFunctions) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(ids(t, "mb BETWEEN 0.5 AND 12.5"), (Ids{2, 8}));
    EXPECT_EQ(ids(t, "mb NOT BETWEEN 1 AND 100"), (Ids{6, 8}));
    EXPECT_EQ(ids(t, "HOUR(ts) BETWEEN 7 AND 9"), (Ids{1, 2, 5}));
    EXPECT_EQ(ids(t, "WEEKDAY(ts) IN (6, 7)"), (Ids{8}));  // 2026-11-08 is a Sunday
    EXPECT_EQ(ids(t, "DATE(ts) = '2026-11-03'"), (Ids{3, 4}));
    EXPECT_EQ(ids(t, "ts > '2026-11-03 23:59:58'"), (Ids{4, 5, 6, 7, 8}));
}

TEST(Filter, KernelNarrowsSelectionWithinABatch) {
    const Table t = fixtures::tiny_table();
    const BoundQuery q = bind_query(parse_sql("SELECT * FROM cdr WHERE pence > 5"), t, "cdr");
    std::vector<std::uint32_t> sel;
    filter_batch(q.filter, t.segments()[0], 1, 3, sel);  // rows 1..3 of segment 0
    EXPECT_EQ(sel, (std::vector<std::uint32_t>{3}));     // pence 3, NULL, 12
}

TEST(Aggregate, GlobalAggregatesIgnoreNullsAndAlwaysReturnOneRow) {
    const Table t = fixtures::tiny_table();
    const auto r = rows(t,
                        "SELECT COUNT(*), COUNT(secs), SUM(secs), AVG(secs), MIN(mb), MAX(ts), "
                        "COUNT(DISTINCT region) FROM cdr");
    ASSERT_EQ(r.size(), 1U);
    EXPECT_EQ(std::get<std::int64_t>(r[0][0]), 8);
    EXPECT_EQ(std::get<std::int64_t>(r[0][1]), 3);
    EXPECT_EQ(std::get<std::int64_t>(r[0][2]), 405);
    EXPECT_DOUBLE_EQ(std::get<double>(r[0][3]), 135.0);
    EXPECT_DOUBLE_EQ(std::get<double>(r[0][4]), 0.5);
    EXPECT_EQ(std::get<std::int64_t>(r[0][5]), *parse_timestamp("2026-11-08 10:00:00"));
    EXPECT_EQ(std::get<std::int64_t>(r[0][6]), 3);  // NULL is not a distinct value

    const auto empty = rows(t, "SELECT COUNT(*), SUM(secs) FROM cdr WHERE id > 100");
    ASSERT_EQ(empty.size(), 1U);
    EXPECT_EQ(std::get<std::int64_t>(empty[0][0]), 0);
    EXPECT_TRUE(is_null(empty[0][1]));
    EXPECT_TRUE(rows(t, "SELECT region, COUNT(*) FROM cdr WHERE id > 100 GROUP BY region").empty());
}

TEST(Aggregate, NullFormsItsOwnGroupAndSortsLast) {
    const Table t = fixtures::tiny_table();
    const auto r = rows(t, "SELECT region, COUNT(*) AS n FROM cdr GROUP BY region ORDER BY region");
    ASSERT_EQ(r.size(), 4U);
    EXPECT_EQ(std::get<std::string>(r[0][0]), "London");
    EXPECT_EQ(std::get<std::int64_t>(r[0][1]), 3);
    EXPECT_TRUE(is_null(r[3][0]));
    const auto desc =
        rows(t, "SELECT region, COUNT(*) AS n FROM cdr GROUP BY region ORDER BY region DESC");
    EXPECT_TRUE(is_null(desc[3][0]));  // NULLS LAST in both directions
}

TEST(Aggregate, ChoosesStrategyFromKeyCardinality) {
    const Table t = fixtures::tiny_table();
    const auto strategy = [&](const std::string& sql) {
        return execute(t, "cdr", sql).stats.strategy;
    };
    EXPECT_EQ(strategy("SELECT COUNT(*) FROM cdr"), "single group");
    EXPECT_NE(strategy("SELECT region, COUNT(*) FROM cdr GROUP BY region").find("dense"),
              std::string::npos);
    EXPECT_NE(strategy("SELECT HOUR(ts), COUNT(*) FROM cdr GROUP BY HOUR(ts)").find("dense"),
              std::string::npos);
    EXPECT_NE(strategy("SELECT secs, COUNT(*) FROM cdr GROUP BY secs").find("hash"),
              std::string::npos);
    EXPECT_NE(strategy("SELECT region, kind, COUNT(*) FROM cdr GROUP BY region, kind").find("hash"),
              std::string::npos);
}

TEST(Aggregate, SumOverflowIsReportedNotWrapped) {
    const Table t = fixtures::table_from_csv("v\n9223372036854775807\n1\n");
    EXPECT_THROW((void)rows(t, "SELECT SUM(v) FROM cdr"), QueryError);
    EXPECT_EQ(std::get<std::int64_t>(rows(t, "SELECT MAX(v) FROM cdr")[0][0]),
              9223372036854775807LL);
}

TEST(Projection, LimitStopsEarlyWithoutOrderBy) {
    const Table t = fixtures::generated_table(10'000, 1000);
    ExecOptions o;
    const QueryResult r = execute(t, "cdr", "SELECT record_id, region FROM cdr LIMIT 5", o);
    EXPECT_EQ(r.result.rows.size(), 5U);
    EXPECT_LT(r.stats.rows_scanned, 10'000U);
}

TEST(Projection, OrderByWithLimitReturnsTopRows) {
    const Table t = fixtures::tiny_table();
    const auto r = rows(t, "SELECT id, mb FROM cdr WHERE mb IS NOT NULL ORDER BY mb DESC LIMIT 2");
    ASSERT_EQ(r.size(), 2U);
    EXPECT_EQ(std::get<std::int64_t>(r[0][0]), 6);
    EXPECT_EQ(std::get<std::int64_t>(r[1][0]), 2);
}

TEST(Explain, DescribesPlanWithoutExecuting) {
    const Table t = fixtures::tiny_table();
    const QueryResult r =
        execute(t, "cdr", "EXPLAIN SELECT region, COUNT(*) FROM cdr WHERE id > 4 GROUP BY region");
    EXPECT_TRUE(r.explain_only);
    EXPECT_TRUE(r.result.rows.empty());
    EXPECT_NE(r.plan.find("1 segment(s) skipped"), std::string::npos);
    EXPECT_NE(r.plan.find("id > 4"), std::string::npos);
    EXPECT_NE(r.plan.find("dense array on region"), std::string::npos);
}

TEST(Parallel, ResultsDoNotDependOnThreadCount) {
    const Table t = fixtures::generated_table(30'000, 1000);
    const std::string sql =
        "SELECT region, tariff, COUNT(*) AS n, SUM(charge_pence) AS p, COUNT(DISTINCT "
        "subscriber) AS subs, MIN(started_at), MAX(duration_s) FROM cdr WHERE event_type IN "
        "('voice', 'sms') GROUP BY region, tariff ORDER BY region, tariff";
    const auto one = rows(t, sql, 1);
    for (const unsigned threads : {2U, 4U, 8U}) {
        EXPECT_EQ(rows(t, sql, threads), one) << threads << " threads";
    }
}

TEST(Format, RendersTableCsvAndJson) {
    const Table t = fixtures::tiny_table();
    const ResultSet r = execute(t, "cdr",
                                "SELECT region, MAX(ts) AS last, AVG(mb) FROM cdr GROUP BY region "
                                "ORDER BY region LIMIT 3")
                            .result;
    std::ostringstream table;
    print_result(table, r, OutputFormat::Table);
    EXPECT_NE(table.str().find("London   | 2026-11-06 17:30:00"), std::string::npos);
    EXPECT_NE(table.str().find("(3 rows)"), std::string::npos);
    std::ostringstream csv;
    print_result(csv, r, OutputFormat::Csv);
    EXPECT_EQ(csv.str().substr(0, csv.str().find('\n')), "region,last,AVG(mb)");
    std::ostringstream json;
    print_result(json, r, OutputFormat::Json);
    EXPECT_NE(json.str().find("{\"region\":\"London\",\"last\":\"2026-11-06 17:30:00\","
                              "\"AVG(mb)\":12.50"),
              std::string::npos);
    EXPECT_NE(json.str().find("\"AVG(mb)\":null"), std::string::npos);  // Wales has no data rows
    EXPECT_EQ(with_commas(1234567), "1,234,567");
    EXPECT_EQ(json_quote("a\"b\n"), "\"a\\\"b\\n\"");
    EXPECT_THROW((void)parse_format("xml"), QueryError);
}
