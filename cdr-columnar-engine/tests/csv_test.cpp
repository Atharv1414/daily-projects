#include "cdrq/csv.hpp"

#include <gtest/gtest.h>

#include <sstream>

#include "cdrq/generator.hpp"
#include "helpers.hpp"

using namespace cdrq;

TEST(CsvReader, HandlesQuotesEmbeddedCommasNewlinesAndCrlf) {
    std::istringstream in("a,b,c\r\n\"x, y\",\"he said \"\"hi\"\"\",\"two\nlines\"\r\n,,\n");
    CsvReader r(in);
    std::vector<std::string> f;
    ASSERT_TRUE(r.next(f));
    EXPECT_EQ(f, (std::vector<std::string>{"a", "b", "c"}));
    ASSERT_TRUE(r.next(f));
    EXPECT_EQ(f, (std::vector<std::string>{"x, y", "he said \"hi\"", "two\nlines"}));
    ASSERT_TRUE(r.next(f));
    EXPECT_EQ(f, (std::vector<std::string>{"", "", ""}));
    EXPECT_EQ(r.record_line(), 4U);
    EXPECT_FALSE(r.next(f));
}

TEST(CsvReader, UnterminatedQuoteIsAnError) {
    std::istringstream in("a\n\"never closed\n");
    CsvReader r(in);
    std::vector<std::string> f;
    ASSERT_TRUE(r.next(f));
    EXPECT_THROW((void)r.next(f), QueryError);
}

TEST(CsvWriter, RoundTripsAwkwardValues) {
    const std::vector<std::string> row{"plain", "with,comma", "quote\"inside", "", "line\nbreak"};
    std::stringstream s;
    write_csv_row(s, row);
    CsvReader r(s);
    std::vector<std::string> back;
    ASSERT_TRUE(r.next(back));
    EXPECT_EQ(back, row);
}

TEST(Loader, InfersTypesIgnoringNulls) {
    EXPECT_EQ(infer_type({"1", "", "-3"}), ColumnType::Int64);
    EXPECT_EQ(infer_type({"1", "2.5"}), ColumnType::Float64);
    EXPECT_EQ(infer_type({"2026-11-01 10:00:00", ""}), ColumnType::Timestamp);
    EXPECT_EQ(infer_type({"LDN", "1"}), ColumnType::String);
    EXPECT_EQ(infer_type({"", ""}), ColumnType::String);
}

TEST(Loader, InferenceToleratesARareCorruptValue) {
    std::vector<std::string> mostly_ints(200, "7");
    mostly_ints[13] = "seven";
    EXPECT_EQ(infer_type(mostly_ints), ColumnType::Int64);
    mostly_ints[14] = "eight";
    mostly_ints[15] = "nine";
    EXPECT_EQ(infer_type(mostly_ints), ColumnType::String);  // 1.5% bad: not a typo any more
}

TEST(Loader, RejectsBadRowsWithLineNumbersAndKeepsGoodOnes) {
    std::istringstream in(
        "id,ts,amount\n1,2026-11-01,10\n2,not-a-date,20\n3,2026-11-02\n4,,x\n5,,\n");
    const Schema schema(
        {{"id", ColumnType::Int64}, {"ts", ColumnType::Timestamp}, {"amount", ColumnType::Int64}});
    LoadOptions o;
    o.max_reject_ratio = 1.0;
    const LoadResult r = load_csv(in, schema, o);
    EXPECT_EQ(r.report.rows_loaded, 2U);
    EXPECT_EQ(r.report.rows_rejected, 3U);
    ASSERT_EQ(r.report.samples.size(), 3U);
    EXPECT_EQ(r.report.samples[0].line, 3U);
    EXPECT_NE(r.report.samples[0].reason.find("TIMESTAMP"), std::string::npos);
    EXPECT_NE(r.report.samples[1].reason.find("expected 3 fields"), std::string::npos);
    EXPECT_EQ(r.table.row_count(), 2U);  // a rejected row never leaves partial columns
}

TEST(Loader, FailsWhenRejectRatioIsExceeded) {
    std::istringstream in("id\n1\nx\ny\n");
    LoadOptions o;
    o.max_reject_ratio = 0.5;
    EXPECT_THROW((void)load_csv(in, Schema({{"id", ColumnType::Int64}}), o), QueryError);
}

TEST(Loader, HeaderMustMatchAnExplicitSchema) {
    std::istringstream in("id,when\n1,2026-11-01\n");
    const Schema schema({{"id", ColumnType::Int64}, {"ts", ColumnType::Timestamp}});
    EXPECT_THROW((void)load_csv(in, schema), QueryError);
    std::istringstream empty("");
    EXPECT_THROW((void)load_csv(empty), QueryError);
    EXPECT_THROW(Schema({{"a", ColumnType::Int64}, {"A", ColumnType::Int64}}), QueryError);
}

TEST(Loader, SealsSegmentsAndBuildsZoneMaps) {
    const Table t = fixtures::tiny_table();  // 8 rows in segments of 4
    ASSERT_EQ(t.segments().size(), 2U);
    const ZoneMap& secs = t.segments()[0].columns[4].zone;  // secs: 60, -, 300, -
    EXPECT_EQ(secs.min_int, 60);
    EXPECT_EQ(secs.max_int, 300);
    EXPECT_EQ(secs.null_count, 2U);
    const ZoneMap& region = t.segments()[1].columns[2].zone;  // Scotland, NULL, London, Scotland
    EXPECT_TRUE(region.codes_complete);
    EXPECT_EQ(region.codes.size(), 2U);
    EXPECT_EQ(region.null_count, 1U);
}

TEST(Generator, IsDeterministicAndLoadsCleanly) {
    GeneratorOptions g;
    g.rows = 5000;
    std::stringstream a;
    std::stringstream b;
    generate_cdr_csv(a, g);
    generate_cdr_csv(b, g);
    EXPECT_EQ(a.str(), b.str());
    const LoadResult r = load_csv(a, cdr_schema());
    EXPECT_EQ(r.report.rows_rejected, 0U);
    EXPECT_EQ(r.report.rows_loaded, 5000U);
    EXPECT_GT(r.report.nulls, 0U);  // unrated charges, no duration on sms, ...
}

TEST(Generator, MalformedRowsAreRejectedNotLoaded) {
    GeneratorOptions g;
    g.rows = 4000;
    g.malformed_rate = 0.01;
    std::stringstream s;
    generate_cdr_csv(s, g);
    const LoadResult r = load_csv(s, cdr_schema());
    EXPECT_GT(r.report.rows_rejected, 10U);
    EXPECT_EQ(r.report.rows_loaded + r.report.rows_rejected, 4000U);
}
