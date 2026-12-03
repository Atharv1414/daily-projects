#include <gtest/gtest.h>

#include "cdrq/plan.hpp"
#include "helpers.hpp"

using namespace cdrq;
using Kind = BoundPredicate::Kind;

namespace {

BoundQuery bound(const Table& t, const std::string& sql) {
    return bind_query(parse_sql(sql), t, "cdr");
}

BoundPredicate where(const Table& t, const std::string& cond) {
    return bound(t, "SELECT * FROM cdr WHERE " + cond).filter;
}

std::string error_of(const Table& t, const std::string& sql) {
    try {
        (void)bound(t, sql);
    } catch (const QueryError& e) {
        return e.what();
    }
    return "no error";
}

}  // namespace

TEST(Binder, PushesNotDownWithDeMorgan) {
    const Table t = fixtures::tiny_table();
    const BoundPredicate p = where(t, "NOT (secs > 10 AND region = 'London')");
    ASSERT_EQ(p.kind, Kind::Or);
    ASSERT_EQ(p.children.size(), 2U);
    EXPECT_EQ(p.children[0].kind, Kind::CompareInt);
    EXPECT_EQ(p.children[0].op, CompareOp::Le);
    EXPECT_EQ(p.children[1].kind, Kind::InSet);
    EXPECT_TRUE(p.children[1].negated);
    EXPECT_EQ(describe(where(t, "NOT NOT secs IS NULL"), t), "secs IS NULL");
}

TEST(Binder, FoldsUnknownDictionaryValuesToConstants) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(where(t, "region = 'Atlantis'").kind, Kind::False);
    // != on a missing value keeps every non-null row
    const BoundPredicate ne = where(t, "region != 'Atlantis'");
    EXPECT_EQ(ne.kind, Kind::IsNull);
    EXPECT_TRUE(ne.negated);
    // AND with FALSE collapses, OR with FALSE drops the branch
    EXPECT_EQ(where(t, "secs > 1 AND region = 'Atlantis'").kind, Kind::False);
    EXPECT_EQ(where(t, "secs > 1 OR region = 'Atlantis'").kind, Kind::CompareInt);
}

TEST(Binder, RewritesFractionalLiteralsOnIntegerColumns) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(where(t, "secs = 2.5").kind, Kind::False);
    const BoundPredicate lt = where(t, "secs < 59.5");
    EXPECT_EQ(lt.op, CompareOp::Le);
    EXPECT_EQ(lt.lo_int, 59);
    const BoundPredicate ge = where(t, "secs >= 59.5");
    EXPECT_EQ(ge.op, CompareOp::Gt);
    EXPECT_EQ(ge.lo_int, 59);
    const BoundPredicate between = where(t, "secs BETWEEN 0.5 AND 60.9");
    EXPECT_EQ(between.lo_int, 1);
    EXPECT_EQ(between.hi_int, 60);
}

TEST(Binder, NullLiteralsFollowThreeValuedLogic) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(where(t, "secs = NULL").kind, Kind::False);
    EXPECT_EQ(where(t, "NOT (secs = NULL)").kind, Kind::False);
    EXPECT_EQ(where(t, "secs NOT IN (60, NULL)").kind, Kind::False);
    EXPECT_EQ(where(t, "secs IN (60, NULL)").kind, Kind::InSet);
}

TEST(Binder, ParsesTimestampLiteralsForTimestampAndDateOperands) {
    const Table t = fixtures::tiny_table();
    const BoundPredicate ts = where(t, "ts >= '2026-11-03'");
    EXPECT_EQ(ts.lo_int, *parse_timestamp("2026-11-03"));
    const BoundPredicate d = where(t, "DATE(ts) = '2026-11-03'");
    EXPECT_EQ(d.lo_int, days_from_civil(2026, 11, 3));
    EXPECT_NE(error_of(t, "SELECT * FROM cdr WHERE ts > '3 Nov'").find("valid date"),
              std::string::npos);
}

TEST(Binder, RejectsInvalidQueriesWithUsefulMessages) {
    const Table t = fixtures::tiny_table();
    EXPECT_NE(error_of(t, "SELECT nope FROM cdr").find("unknown column 'nope'"), std::string::npos);
    EXPECT_NE(error_of(t, "SELECT * FROM calls").find("unknown table"), std::string::npos);
    EXPECT_NE(error_of(t, "SELECT region, COUNT(*) FROM cdr").find("GROUP BY"), std::string::npos);
    EXPECT_NE(error_of(t, "SELECT SUM(region) FROM cdr").find("numeric"), std::string::npos);
    EXPECT_NE(error_of(t, "SELECT * FROM cdr WHERE region > 'A'").find("dictionary-encoded"),
              std::string::npos);
    EXPECT_NE(error_of(t, "SELECT HOUR(secs) FROM cdr").find("TIMESTAMP"), std::string::npos);
    EXPECT_NE(error_of(t, "SELECT COUNT(*), * FROM cdr").find("SELECT *"), std::string::npos);
    EXPECT_NE(error_of(t, "SELECT id FROM cdr ORDER BY 3").find("out of range"), std::string::npos);
    EXPECT_NE(error_of(t, "SELECT id FROM cdr ORDER BY secs").find("selected column"),
              std::string::npos);
    EXPECT_NE(error_of(t, "SELECT * FROM cdr WHERE secs = 'x'").find("string"), std::string::npos);
}

TEST(Binder, MapsSelectListToKeysAggregatesAndOrder) {
    const Table t = fixtures::tiny_table();
    const BoundQuery q = bound(t,
                               "SELECT COUNT(*) AS n, region, AVG(mb) FROM cdr GROUP BY region "
                               "ORDER BY n DESC, region");
    ASSERT_TRUE(q.aggregate);
    ASSERT_EQ(q.outputs.size(), 3U);
    EXPECT_EQ(q.outputs[0].source, OutputColumn::Source::Aggregate);
    EXPECT_EQ(q.outputs[1].source, OutputColumn::Source::Key);
    EXPECT_EQ(q.outputs[2].type, ColumnType::Float64);
    ASSERT_EQ(q.order.size(), 2U);
    EXPECT_EQ(q.order[0].output, 0U);
    EXPECT_TRUE(q.order[0].descending);
    EXPECT_EQ(q.order[1].output, 1U);
}
