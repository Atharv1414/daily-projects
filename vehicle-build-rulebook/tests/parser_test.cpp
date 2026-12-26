#include "buildbook/parser.hpp"

#include <gtest/gtest.h>

#include "buildbook/generator.hpp"
#include "support.hpp"

namespace buildbook {
namespace {

constexpr const char* kSmall = R"(
rulebook "Small"   # a comment
family ENG "Engine" one { PET "Petrol" DSL "Diesel" mass 40 price 900 }
family TOW "Tow bar" optional { BALL "Ball" mass 20 }
rule R1 "Needs torque": BALL -> DSL from 2027-02-01 until 2027-06-30;
)";

std::string error_of(const std::string& text) {
    try {
        (void)parse_rulebook(text);
    } catch (const ParseError& e) {
        return e.what();
    }
    return "no error";
}

std::string with_rule(const std::string& condition) {
    return "rulebook \"T\"\nfamily A \"A\" any { P \"p\" Q \"q\" S \"s\" }\nrule R \"r\": " +
           condition + ";";
}

TEST(Parser, ReadsFamiliesOptionsAndDates) {
    const Rulebook book = parse_rulebook(kSmall);
    EXPECT_EQ(book.title, "Small");
    ASSERT_EQ(book.families.size(), 2U);
    EXPECT_EQ(book.families[1].choice, Choice::Optional);
    const Option& diesel = book.options[*book.find_option("DSL")];
    EXPECT_EQ(diesel.mass_kg, 40);
    EXPECT_EQ(diesel.price_gbp, 900);
    ASSERT_EQ(book.rules.size(), 1U);
    EXPECT_EQ(book.rules[0].from, parse_date("2027-02-01"));
}

TEST(Parser, RuleDatesIncludeBothEnds) {
    const Rule rule = parse_rulebook(kSmall).rules[0];
    EXPECT_FALSE(rule.active_on(*parse_date("2027-01-31")));
    EXPECT_TRUE(rule.active_on(*parse_date("2027-02-01")));
    EXPECT_TRUE(rule.active_on(*parse_date("2027-06-30")));
    EXPECT_FALSE(rule.active_on(*parse_date("2027-07-01")));
}

struct Precedence {
    const char* written;
    const char* meant;
};
class ParserPrecedence : public ::testing::TestWithParam<Precedence> {};
TEST_P(ParserPrecedence, BindsAsDocumented) {
    const Rulebook book = parse_rulebook(with_rule(GetParam().written));
    EXPECT_EQ(book.to_text(*book.rules[0].condition), GetParam().meant);
}
INSTANTIATE_TEST_SUITE_P(
    Operators, ParserPrecedence,
    ::testing::Values(Precedence{"P | Q & S", "(P | (Q & S))"}, Precedence{"!P & Q", "(!P & Q)"},
                      Precedence{"P -> Q -> S", "(P -> (Q -> S))"},
                      Precedence{"P | Q <-> S", "((P | Q) <-> S)"}, Precedence{"P->Q", "(P -> Q)"},
                      Precedence{"!(P | Q)", "!(P | Q)"},
                      Precedence{"atmost 1 (P, Q & S)", "atmost 1 (P, (Q & S))"},
                      Precedence{"P -> mass <= 40", "(P -> mass <= 40)"}),
    [](const auto& test) { return "Case" + std::to_string(test.index); });

TEST(Parser, ErrorsSayWhereAndSuggestTheNearestCode) {
    const std::string message =
        error_of("rulebook \"T\"\nfamily A \"A\" any { AIRCON \"Air\" }\nrule R \"r\": ARICON;");
    EXPECT_EQ(message, "line 3, column 13: no option is called ARICON; did you mean AIRCON?");
}

TEST(Parser, RejectsMistakes) {
    EXPECT_NE(error_of("family A").find("expected 'rulebook'"), std::string::npos);
    EXPECT_NE(error_of("rulebook \"T").find("no closing quote"), std::string::npos);
    EXPECT_NE(error_of("rulebook \"T\" family A \"A\" one { }").find("has no options"),
              std::string::npos);
    EXPECT_NE(
        error_of("rulebook \"T\" family A \"A\" one { P \"p\" P \"p\" }").find("defined twice"),
        std::string::npos);
    EXPECT_NE(error_of(with_rule("P &")).find("expected an option code"), std::string::npos);
    EXPECT_NE(error_of(with_rule("(P")).find("expected ')'"), std::string::npos);
    EXPECT_NE(error_of(with_rule("P ? Q")).find("unexpected character"), std::string::npos);
    EXPECT_NE(error_of(with_rule("P from 2027-02-30")).find("expected a date"), std::string::npos);
    EXPECT_NE(error_of(with_rule("P from 2027-03-02 until 2027-03-01")).find("ends before"),
              std::string::npos);
    EXPECT_NE(error_of(with_rule("mass <= 99999999999999999999")).find("whole number"),
              std::string::npos);
}

TEST(Parser, DeepNestingIsAnErrorAndNotACrash) {
    EXPECT_NE(error_of(with_rule(std::string(100'000, '(') + "P")).find("nested too deeply"),
              std::string::npos);
}

TEST(Parser, WritingAndReadingBackChangesNothing) {
    const Rulebook sample =
        load_rulebook(std::string(BUILDBOOK_DATA_DIR) + "/harrock_carrier.rules");
    const Rulebook generated = generate_book({}).book;
    for (const Rulebook* book : {&sample, &generated}) {
        const std::string text = book->to_text();
        EXPECT_EQ(parse_rulebook(text).to_text(), text);
    }
}

TEST(Selection, UnknownCodesGetASuggestion) {
    const Rulebook book = parse_rulebook(kSmall);
    EXPECT_EQ(parse_selection(book, "DSL, BALL").ids().size(), 2U);
    EXPECT_THROW((void)parse_selection(book, "DLS"), std::invalid_argument);
}

TEST(Dates, OnlyRealDatesAreAccepted) {
    EXPECT_TRUE(parse_date("2028-02-29"));
    for (const char* bad :
         {"2027-02-29", "2027-13-01", "27-01-01", "2027/01/01", "2027-1-01", "abcd-ef-gh"}) {
        EXPECT_FALSE(parse_date(bad)) << bad;
    }
    EXPECT_EQ(to_string(*parse_date("2027-03-01")), "2027-03-01");
}

TEST(Evaluator, ReportsBrokenFamiliesAndRules) {
    const Rulebook book = parse_rulebook(kSmall);
    EXPECT_EQ(broken_families(book, parse_selection(book, "BALL")).size(), 1U);     // no engine
    EXPECT_EQ(broken_families(book, parse_selection(book, "PET DSL")).size(), 1U);  // two engines
    EXPECT_TRUE(broken_families(book, parse_selection(book, "PET")).empty());
    const auto spring = book.active_rules(*parse_date("2027-03-01"));
    EXPECT_EQ(broken_rules(book, parse_selection(book, "PET BALL"), spring).size(), 1U);
    EXPECT_TRUE(broken_rules(book, parse_selection(book, "DSL BALL"), spring).empty());
}

}  // namespace
}  // namespace buildbook
