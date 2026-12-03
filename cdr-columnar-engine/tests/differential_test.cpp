// Differential testing: hundreds of randomly generated queries must give the same answer
// from the vectorised engine (several thread counts, zone maps on and off) and from the
// row-at-a-time reference interpreter.
#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>

#include "cdrq/naive.hpp"
#include "helpers.hpp"

using namespace cdrq;

namespace {

class QueryFuzzer {
  public:
    explicit QueryFuzzer(std::uint64_t seed) : rng_(seed) {}

    std::string predicate(int depth = 0) {
        const auto roll = rng_.below(depth >= 2 ? 6 : 9);
        switch (roll) {
            case 6:
                return "(" + predicate(depth + 1) + " AND " + predicate(depth + 1) + ")";
            case 7:
                return "(" + predicate(depth + 1) + " OR " + predicate(depth + 1) + ")";
            case 8:
                return "NOT " + predicate(depth + 1);
            default:
                return leaf();
        }
    }

    std::string query() {
        static const std::vector<std::string> keys{
            "region",           "tariff",  "event_type", "HOUR(started_at)", "WEEKDAY(started_at)",
            "DATE(started_at)", "country", "dropped",    "direction"};
        static const std::vector<std::string> aggs{
            "COUNT(*)",        "COUNT(duration_s)", "SUM(charge_pence)", "MIN(started_at)",
            "MAX(data_mb)",    "AVG(duration_s)",   "SUM(data_mb)",      "COUNT(DISTINCT cell_id)",
            "MIN(duration_s)", "MAX(charge_pence)", "AVG(data_mb)"};
        std::string sql = "SELECT ";
        const bool grouped = rng_.chance(0.8);
        std::vector<std::string> group;
        if (grouped) {
            const auto n = 1 + rng_.below(2);
            for (std::uint64_t i = 0; i < n; ++i) {
                const std::string& k = keys[rng_.below(keys.size())];
                if (std::find(group.begin(), group.end(), k) == group.end()) {
                    group.push_back(k);
                }
            }
        }
        std::vector<std::string> items = group;
        const auto naggs = 1 + rng_.below(3);
        for (std::uint64_t i = 0; i < naggs; ++i) {
            items.push_back(aggs[rng_.below(aggs.size())]);
        }
        for (std::size_t i = 0; i < items.size(); ++i) {
            sql += (i ? ", " : "") + items[i];
        }
        sql += " FROM cdr";
        if (rng_.chance(0.85)) {
            sql += " WHERE " + predicate();
        }
        if (!group.empty()) {
            sql += " GROUP BY ";
            for (std::size_t i = 0; i < group.size(); ++i) {
                sql += (i ? ", " : "") + group[i];
            }
        }
        return sql;
    }

  private:
    std::string leaf() {
        static const std::vector<std::string> regions{"'London'", "'Wales'", "'Scotland'",
                                                      "'Nowhere'", "'North West'"};
        static const std::vector<std::string> ops{"=", "!=", "<", "<=", ">", ">="};
        const std::string op = ops[rng_.below(ops.size())];
        switch (rng_.below(12)) {
            case 0:
                return "region " + std::string(rng_.chance(0.5) ? "=" : "!=") + " " +
                       regions[rng_.below(regions.size())];
            case 1:
                return "event_type " + std::string(rng_.chance(0.5) ? "IN" : "NOT IN") +
                       " ('voice', 'data', 'fax')";
            case 2:
                return "duration_s " + op + " " + std::to_string(rng_.below(400));
            case 3:
                return "data_mb " + op + " " + std::to_string(rng_.below(300)) + ".5";
            case 4:
                return "charge_pence " + op + " " + std::to_string(rng_.below(60)) +
                       (rng_.chance(0.3) ? ".5" : "");
            case 5:
                return "started_at " + op + " '2026-11-" + std::to_string(10 + rng_.below(20)) +
                       " 12:00:00'";
            case 6:
                return "HOUR(started_at) BETWEEN " + std::to_string(rng_.below(12)) + " AND " +
                       std::to_string(8 + rng_.below(16));
            case 7:
                return "WEEKDAY(started_at) " + std::string(rng_.chance(0.5) ? "IN" : "NOT IN") +
                       " (6, 7)";
            case 8:
                return std::string(rng_.chance(0.5) ? "charge_pence" : "duration_s") +
                       (rng_.chance(0.5) ? " IS NULL" : " IS NOT NULL");
            case 9:
                return "duration_s " + std::string(rng_.chance(0.5) ? "" : "NOT ") + "BETWEEN " +
                       std::to_string(rng_.below(100)) + " AND " +
                       std::to_string(50 + rng_.below(500));
            case 10:
                return "DATE(started_at) " + op + " '2026-11-" +
                       std::to_string(10 + rng_.below(20)) + "'";
            default:
                return "dropped IN (1, NULL)";
        }
    }

    Rng rng_;
};

bool same_value(const Value& a, const Value& b) {
    if (std::holds_alternative<double>(a) || std::holds_alternative<double>(b)) {
        if (is_null(a) || is_null(b)) {
            return is_null(a) && is_null(b);
        }
        const double x = std::holds_alternative<double>(a)
                             ? std::get<double>(a)
                             : static_cast<double>(std::get<std::int64_t>(a));
        const double y = std::holds_alternative<double>(b)
                             ? std::get<double>(b)
                             : static_cast<double>(std::get<std::int64_t>(b));
        return std::fabs(x - y) <= 1e-6 * std::max(1.0, std::fabs(x));
    }
    return compare_values(a, b) == 0;
}

void sort_rows(std::vector<std::vector<Value>>& rows) {
    std::sort(rows.begin(), rows.end(), [](const auto& a, const auto& b) {
        for (std::size_t i = 0; i < a.size(); ++i) {
            const int c = compare_values(a[i], b[i]);
            if (c != 0) {
                return c < 0;
            }
        }
        return false;
    });
}

void expect_same(std::vector<std::vector<Value>> a, std::vector<std::vector<Value>> b,
                 const std::string& sql) {
    sort_rows(a);
    sort_rows(b);
    ASSERT_EQ(a.size(), b.size()) << sql;
    for (std::size_t r = 0; r < a.size(); ++r) {
        ASSERT_EQ(a[r].size(), b[r].size()) << sql;
        for (std::size_t c = 0; c < a[r].size(); ++c) {
            ASSERT_TRUE(same_value(a[r][c], b[r][c]))
                << sql << "\n row " << r << " col " << c << ": "
                << format_value(a[r][c], ColumnType::Float64) << " vs "
                << format_value(b[r][c], ColumnType::Float64);
        }
    }
}

class Differential : public ::testing::TestWithParam<std::uint64_t> {};

TEST_P(Differential, VectorisedEngineMatchesReferenceInterpreter) {
    static const Table table = fixtures::generated_table(6000, 512);
    QueryFuzzer fuzz(GetParam());
    for (int i = 0; i < 40; ++i) {
        const std::string sql = fuzz.query();
        const ResultSet expected = execute_naive(table, "cdr", sql);
        for (const unsigned threads : {1U, 3U}) {
            ExecOptions o;
            o.threads = threads;
            o.batch_rows = 100 + 37 * threads;
            o.use_zone_maps = threads == 1;
            expect_same(execute(table, "cdr", sql, o).result.rows, expected.rows, sql);
        }
    }
}

INSTANTIATE_TEST_SUITE_P(Seeds, Differential, ::testing::Values(1U, 2U, 3U, 4U, 5U));

TEST(Differential, ProjectionsMatchIncludingOrderAndLimit) {
    const Table table = fixtures::generated_table(3000, 256);
    for (const char* sql :
         {"SELECT record_id, region, charge_pence FROM cdr WHERE region = 'Wales' AND "
          "charge_pence > 10 ORDER BY charge_pence DESC, record_id LIMIT 25",
          "SELECT * FROM cdr WHERE NOT (event_type IN ('sms', 'data') OR duration_s < 120) "
          "ORDER BY record_id",
          "SELECT record_id, HOUR(started_at) FROM cdr WHERE dropped = 1 ORDER BY 1 LIMIT 10"}) {
        const auto a = execute(table, "cdr", sql).result.rows;
        const auto b = execute_naive(table, "cdr", sql).rows;
        ASSERT_EQ(a.size(), b.size()) << sql;
        for (std::size_t r = 0; r < a.size(); ++r) {
            for (std::size_t c = 0; c < a[r].size(); ++c) {
                EXPECT_TRUE(same_value(a[r][c], b[r][c])) << sql;
            }
        }
    }
}

}  // namespace
