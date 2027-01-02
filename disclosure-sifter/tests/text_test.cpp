#include "disclosure/text.hpp"

#include <gtest/gtest.h>

#include <set>

namespace disclosure {
namespace {

using Tokens = std::vector<std::string>;

struct WordsCase {
    const char* name;
    std::string text;
    Tokens expected;
};

class WordsTest : public ::testing::TestWithParam<WordsCase> {};

TEST_P(WordsTest, SplitsAsExpected) { EXPECT_EQ(words(GetParam().text), GetParam().expected); }

INSTANTIATE_TEST_SUITE_P(
    Cases, WordsTest,
    ::testing::Values(WordsCase{"Empty", "", {}}, WordsCase{"OnlyPunctuation", " ... -- !?", {}},
                      WordsCase{"CaseAndPunctuation",
                                "The wall, (again) LEAKS.",
                                {"the", "wall", "again", "leaks"}},
                      WordsCase{"LineWrapping", "the\r\nwall\n\n leaks", {"the", "wall", "leaks"}},
                      WordsCase{"StraightApostrophe", "don't", {"dont"}},
                      WordsCase{"CurlyApostrophe", "don\xE2\x80\x99t", {"dont"}},
                      WordsCase{"CurlyQuotesSeparate", "\xE2\x80\x9Cno\xE2\x80\x9D", {"no"}},
                      WordsCase{"NoBreakSpace", "ten\xC2\xA0mm", {"ten", "mm"}},
                      WordsCase{"LongDash", "late\xE2\x80\x94very", {"late", "very"}},
                      WordsCase{"PoundsAreNotDollars",
                                "\xC2\xA3"
                                "5 $5 5%",
                                {"\xC2\xA3"
                                 "5",
                                 "$5", "5%"}},
                      WordsCase{"MinusIsKept", "-5 but re-open", {"-5", "but", "re", "open"}},
                      WordsCase{"AccentsSurvive", "Siobh\xC3\xA1n", {"siobh\xC3\xA1n"}}),
    [](const auto& param) { return param.param.name; });

TEST(HashTest, DifferentWordsHashDifferently) {
    // A zero in the last mixing step once made every word hash to the same value.
    std::set<std::uint64_t> seen;
    for (int i = 0; i < 20000; ++i) seen.insert(hash_bytes("w" + std::to_string(i)));
    EXPECT_EQ(seen.size(), 20000U);
}

TEST(HashTest, LengthSeedAndZeroBytesMatter) {
    using namespace std::string_literals;
    EXPECT_NE(hash_bytes("a\0"s), hash_bytes("a"s));
    EXPECT_NE(hash_bytes("\0\0\0\0\0\0\0\0"s), hash_bytes("\0\0\0\0\0\0\0\0\0"s));
    EXPECT_NE(hash_bytes("a", 1), hash_bytes("a", 2));
    EXPECT_NE(hash_bytes(""), 0U);
}

TEST(HashTest, WordOrderAndBoundariesMatter) {
    EXPECT_NE(hash_words({"not", "safe"}), hash_words({"safe", "not"}));
    EXPECT_NE(hash_words({"ab", "c"}), hash_words({"a", "bc"}));
}

TEST(ShinglesTest, CountsDistinctRuns) {
    EXPECT_EQ(shingles({"a", "b", "c", "d"}, 2).size(), 3U);
    EXPECT_EQ(shingles({"a", "b", "a", "b"}, 2).size(), 2U);
    EXPECT_TRUE(shingles({"a"}, 2).empty());
    EXPECT_TRUE(shingles({"a"}, 0).empty());
}

TEST(JaccardTest, KnownValues) {
    EXPECT_DOUBLE_EQ(jaccard({1, 2, 3}, {2, 3, 4}), 0.5);
    EXPECT_DOUBLE_EQ(jaccard({1, 2}, {1, 2}), 1.0);
    EXPECT_DOUBLE_EQ(jaccard({1}, {2}), 0.0);
    EXPECT_DOUBLE_EQ(jaccard({}, {}), 0.0);
}

}  // namespace
}  // namespace disclosure
