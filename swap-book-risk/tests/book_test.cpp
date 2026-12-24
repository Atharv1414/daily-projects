#include "sbr/book.hpp"

#include <gtest/gtest.h>

#include <sstream>
#include <string>

#include "sbr/errors.hpp"
#include "sbr/pricing.hpp"

namespace sbr {
namespace {

const Date kToday(2026, 12, 23);
const std::string kHeader = "id,kind,side,position,notional,rate,start,end,amortisation,expiry\n";

TEST(BookCsv, RoundTripsToTheSameValue) {
    const Book book = sample_book(kToday, 200, 77);
    std::stringstream file;
    write_csv(book, file);
    const Book copy = read_csv(file);
    ASSERT_EQ(copy.size(), book.size());
    const Market market = sample_market(kToday);
    const auto value = [&market](const Book& b) {
        return book_value(b, PricingContext(market, b, Interpolation::LogLinear));
    };
    EXPECT_EQ(value(copy), value(book));
}

TEST(BookCsv, AcceptsWindowsLineEndingsAndBlankLines) {
    std::stringstream file(
        "id,kind,side,position,notional,rate,start,end,amortisation,expiry\r\n"
        "A,swap,pay,bought,1000000,0.04,2026-12-23,2031-12-23,0,\r\n\r\n");
    EXPECT_EQ(read_csv(file).size(), 1U);
}

struct BadLine {
    const char* line;
    const char* reason;
};
class BadBook : public testing::TestWithParam<BadLine> {};
TEST_P(BadBook, NamesTheLineAndTheReason) {
    std::stringstream file(kHeader + "OK,swap,pay,bought,1e6,0.04,2026-12-23,2031-12-23,0,\n" +
                           GetParam().line + "\n");
    try {
        (void)read_csv(file);
        FAIL() << "accepted: " << GetParam().line;
    } catch (const InputError& error) {
        const std::string what = error.what();
        EXPECT_NE(what.find("line 3"), std::string::npos) << what;
        EXPECT_NE(what.find(GetParam().reason), std::string::npos) << what;
    }
}
INSTANTIATE_TEST_SUITE_P(
    Lines, BadBook,
    testing::Values(
        BadLine{"B,swap,pay,bought,1e6,0.04,2026-12-23,2031-12-23,0", "10 fields"},
        BadLine{"B,swap,pay,bought,-5,0.04,2026-12-23,2031-12-23,0,", "notional"},
        BadLine{"B,swap,pay,bought,1e6,4.0,2026-12-23,2031-12-23,0,", "out of range"},
        BadLine{"B,swap,pay,bought,1e6,four,2026-12-23,2031-12-23,0,", "not a number"},
        BadLine{"B,swap,pays,bought,1e6,0.04,2026-12-23,2031-12-23,0,", "side"},
        BadLine{"B,swap,pay,sold,1e6,0.04,2026-12-23,2031-12-23,0,", "only a swaption"},
        BadLine{"B,swap,pay,bought,1e6,0.04,2031-12-23,2026-12-23,0,", "end after"},
        BadLine{"B,swap,pay,bought,1e6,0.04,2026-12-23,2031-02-30,0,", "calendar"},
        BadLine{"B,swap,pay,bought,1e6,0.04,2026-12-23,2031-12-23,1.5,", "amortisation"},
        BadLine{"B,swaption,pay,bought,1e6,0.04,2027-12-23,2031-12-23,0,", "YYYY-MM-DD"},
        BadLine{"B,swaption,pay,bought,1e6,0.04,2027-12-23,2031-12-23,0,2028-01-04", "expire"},
        BadLine{"B,swaption,pay,bought,1e6,0.04,2027-12-29,2031-12-23,0,2027-12-25", "business"},
        BadLine{"OK,swap,pay,bought,1e6,0.04,2026-12-23,2031-12-23,0,", "twice"}));

TEST(BookCsv, NeedsItsHeader) {
    std::stringstream empty;
    EXPECT_THROW((void)read_csv(empty), InputError);
    std::stringstream wrong("a,b,c\n");
    EXPECT_THROW((void)read_csv(wrong), InputError);
    EXPECT_THROW((void)load_book("/no/such/book.csv"), InputError);
}

TEST(Book, IsUnchangedByATradeItRefuses) {
    Book book = sample_book(kToday, 5, 1);
    EXPECT_THROW(book.add({.id = "BAD", .notional = 0.0}), InputError);
    EXPECT_EQ(book.size(), 5U);
    EXPECT_EQ(book.compiled().size(), 5U);
}

TEST(SampleBook, IsReproducible) {
    std::stringstream a;
    std::stringstream b;
    write_csv(sample_book(kToday, 50, 3), a);
    write_csv(sample_book(kToday, 50, 3), b);
    EXPECT_EQ(a.str(), b.str());
}

}  // namespace
}  // namespace sbr
