#include "cdrq/sql.hpp"

#include <gtest/gtest.h>

using namespace cdrq;

TEST(Lexer, ClassifiesTokensAndUnescapesStrings) {
    const auto t = tokenize(
        "select Region, count(*) from cdr where name = 'O''Neill' -- note\n"
        " and x >= -2.5 and y <> 3");
    ASSERT_GE(t.size(), 10U);
    EXPECT_EQ(t[0].kind, TokenKind::Keyword);
    EXPECT_EQ(t[0].text, "SELECT");
    EXPECT_EQ(t[1].kind, TokenKind::Identifier);
    EXPECT_EQ(t[1].text, "Region");  // identifiers keep their spelling
    bool saw_string = false;
    bool saw_negative = false;
    bool saw_ne = false;
    for (const Token& k : t) {
        saw_string |= k.kind == TokenKind::String && k.text == "O'Neill";
        saw_negative |= k.kind == TokenKind::Decimal && k.text == "-2.5";
        saw_ne |= k.kind == TokenKind::Symbol && k.text == "!=";
    }
    EXPECT_TRUE(saw_string);
    EXPECT_TRUE(saw_negative);
    EXPECT_TRUE(saw_ne);
    EXPECT_EQ(t.back().kind, TokenKind::End);
}

TEST(Lexer, ReportsPositionOfBadCharacter) {
    try {
        (void)tokenize("SELECT a FROM t WHERE a = 1 # comment");
        FAIL() << "expected an error";
    } catch (const QueryError& e) {
        EXPECT_EQ(e.position(), 28U);
    }
    EXPECT_THROW((void)tokenize("SELECT 'open"), QueryError);
}

TEST(Parser, ParsesFullQueryShape) {
    const Query q = parse_sql(
        "EXPLAIN SELECT region, HOUR(started_at) AS h, COUNT(DISTINCT subscriber), "
        "SUM(charge_pence) AS rev FROM cdr WHERE NOT (a = 1 OR b IN ('x', 'y')) AND c "
        "BETWEEN 1 AND 5 AND d IS NOT NULL GROUP BY region, HOUR(started_at) ORDER BY rev "
        "DESC, 1 LIMIT 10;");
    EXPECT_TRUE(q.explain);
    ASSERT_EQ(q.items.size(), 4U);
    EXPECT_EQ(q.items[1].scalar.fn, ScalarFn::Hour);
    EXPECT_EQ(q.items[1].alias, "h");
    EXPECT_EQ(q.items[2].agg, AggFn::CountDistinct);
    EXPECT_EQ(q.items[2].label(), "COUNT(DISTINCT subscriber)");
    ASSERT_TRUE(q.where);
    EXPECT_EQ(q.where->kind, Predicate::Kind::And);
    EXPECT_EQ(q.group_by.size(), 2U);
    ASSERT_EQ(q.order_by.size(), 2U);
    EXPECT_TRUE(q.order_by[0].descending);
    EXPECT_EQ(q.order_by[1].ordinal, 1U);
    EXPECT_EQ(q.limit, 10U);
}

TEST(Parser, AndBindsTighterThanOr) {
    const Query q = parse_sql("SELECT * FROM t WHERE a = 1 OR b = 2 AND c = 3");
    ASSERT_EQ(q.where->kind, Predicate::Kind::Or);
    EXPECT_EQ(q.where->children[1]->kind, Predicate::Kind::And);
}

TEST(Parser, LiteralOnTheLeftIsFlipped) {
    const Query q = parse_sql("SELECT * FROM t WHERE 10 < duration_s");
    EXPECT_EQ(q.where->op, CompareOp::Gt);
    EXPECT_EQ(q.where->operand.column, "duration_s");
}

TEST(Parser, ErrorsNameWhatWasExpected) {
    const auto message = [](const char* sql) {
        try {
            (void)parse_sql(sql);
        } catch (const QueryError& e) {
            return std::string(e.what());
        }
        return std::string("no error");
    };
    EXPECT_NE(message("SELECT FROM cdr").find("expected column name"), std::string::npos);
    EXPECT_NE(message("SELECT a FROM cdr WHERE").find("end of query"), std::string::npos);
    EXPECT_NE(message("SELECT a FROM cdr LIMIT -1").find("LIMIT"), std::string::npos);
    EXPECT_NE(message("SELECT SUM(DISTINCT a) FROM cdr").find("DISTINCT"), std::string::npos);
    EXPECT_NE(message("SELECT a FROM cdr extra").find("after end"), std::string::npos);
    EXPECT_NE(message("SELECT a FROM cdr WHERE a NOT = 1").find("BETWEEN or IN"),
              std::string::npos);
}
