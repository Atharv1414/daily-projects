#include <gtest/gtest.h>

#include "cdrq/executor.hpp"
#include "cdrq/plan.hpp"
#include "helpers.hpp"

using namespace cdrq;

namespace {

Tri check(const Table& t, std::size_t segment, const std::string& cond) {
    const BoundQuery q = bind_query(parse_sql("SELECT * FROM cdr WHERE " + cond), t, "cdr");
    return zone_check(q.filter, t.segments().at(segment));
}

}  // namespace

// Segment 0: ids 1-4, 2026-11-02 .. 2026-11-03, regions London/Wales, secs 60/300 + 2 NULLs.
// Segment 1: ids 5-8, 2026-11-04 .. 2026-11-08, regions Scotland/NULL/London.

TEST(ZoneMaps, RangePredicatesPruneAndProve) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(check(t, 0, "id > 4"), Tri::False);
    EXPECT_EQ(check(t, 1, "id > 4"), Tri::True);
    EXPECT_EQ(check(t, 0, "id BETWEEN 2 AND 3"), Tri::Maybe);
    EXPECT_EQ(check(t, 0, "id NOT BETWEEN 1 AND 4"), Tri::False);
    EXPECT_EQ(check(t, 1, "ts < '2026-11-04'"), Tri::False);
    EXPECT_EQ(check(t, 0, "DATE(ts) = '2026-11-08'"), Tri::False);
}

TEST(ZoneMaps, NullsPreventProvingAMatch) {
    const Table t = fixtures::tiny_table();
    // every non-null secs in segment 0 is >= 60, but two rows are NULL
    EXPECT_EQ(check(t, 0, "secs >= 60"), Tri::Maybe);
    EXPECT_EQ(check(t, 0, "secs IS NULL"), Tri::Maybe);
    EXPECT_EQ(check(t, 0, "id IS NULL"), Tri::False);
    EXPECT_EQ(check(t, 0, "id IS NOT NULL"), Tri::True);
}

TEST(ZoneMaps, DictionaryCodeSetsPruneStringEquality) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(check(t, 0, "region = 'Scotland'"), Tri::False);
    EXPECT_EQ(check(t, 1, "region = 'Wales'"), Tri::False);
    EXPECT_EQ(check(t, 0, "region IN ('London', 'Wales')"), Tri::True);
    EXPECT_EQ(check(t, 0, "region NOT IN ('London', 'Wales')"), Tri::False);
    EXPECT_EQ(check(t, 1, "region IN ('London', 'Scotland')"), Tri::Maybe);  // has a NULL
}

TEST(ZoneMaps, NonMonotoneFunctionsAreNeverPruned) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(check(t, 0, "HOUR(ts) = 3"), Tri::Maybe);
    EXPECT_EQ(check(t, 0, "WEEKDAY(ts) = 7"), Tri::Maybe);
}

TEST(ZoneMaps, BooleanCombinationsUseTheWeakestChild) {
    const Table t = fixtures::tiny_table();
    EXPECT_EQ(check(t, 0, "id > 4 OR region = 'Wales'"), Tri::Maybe);
    EXPECT_EQ(check(t, 1, "id > 4 OR region = 'Wales'"), Tri::True);
    EXPECT_EQ(check(t, 1, "id > 4 AND region = 'Wales'"), Tri::False);
}

TEST(ZoneMaps, ExecutorSkipsSegmentsOnTimeOrderedData) {
    const Table t = fixtures::generated_table(20'000, 1024);
    const QueryResult r = execute(
        t, "cdr", "SELECT COUNT(*) FROM cdr WHERE started_at >= '2026-11-25'", ExecOptions{});
    EXPECT_GT(r.stats.segments_pruned, r.stats.segments_total / 2);
    ExecOptions no_zones;
    no_zones.use_zone_maps = false;
    const QueryResult full =
        execute(t, "cdr", "SELECT COUNT(*) FROM cdr WHERE started_at >= '2026-11-25'", no_zones);
    EXPECT_EQ(full.stats.segments_pruned, 0U);
    EXPECT_EQ(r.result.rows, full.result.rows);  // same answer, far fewer rows read
    EXPECT_LT(r.stats.rows_scanned, full.stats.rows_scanned / 2);
}
