#include "disclosure/threading.hpp"

#include <gtest/gtest.h>

#include <numeric>

#include "disclosure/text.hpp"
#include "support.hpp"

namespace disclosure {
namespace {

using test::email;
using test::kWinter;
using test::quoting;

ThreadReport analyse(const Corpus& corpus) {
    std::vector<ParsedEmail> parsed;
    for (const auto& doc : corpus) parsed.push_back(parse_email(doc));
    std::vector<DocIndex> all(corpus.size());
    std::iota(all.begin(), all.end(), 0U);
    return analyse_threads(corpus, parsed, all);
}

std::vector<std::string> own_words(const std::string& body) {
    return parse_email(email("D", "a@x", kWinter, body)).messages[0].words;
}

TEST(ParseTest, ReadsNestedQuotations) {
    const auto inner = quoting("Second point", "first@x", kWinter, "First point");
    const auto parsed =
        parse_email(email("D", "Third <THIRD@x>", kWinter + 600,
                          quoting("Third point", "second@x", kWinter + 300, inner)));
    ASSERT_EQ(parsed.messages.size(), 3U);
    EXPECT_EQ(parsed.messages[0].from, "third@x");
    EXPECT_EQ(parsed.messages[1].from, "second@x");
    EXPECT_EQ(parsed.messages[2].from, "first@x");
    EXPECT_EQ(parsed.messages[2].words, words("first point"));
    EXPECT_EQ(parsed.messages[2].clock, kWinter);
}

TEST(ParseTest, ReadsOutlookBlocks) {
    const auto parsed = parse_email(email("D", "a@x", kWinter,
                                          "Yes\n\n-----Original Message-----\nFrom: Bo Ash\n"
                                          "<bo@x>\nSent: 15 January 2026 10:02\nSubject: Wall\n\n"
                                          "Is it safe?"));
    ASSERT_EQ(parsed.messages.size(), 2U);
    EXPECT_EQ(parsed.messages[1].from, "bo@x");
    EXPECT_EQ(parsed.messages[1].words, words("is it safe"));
}

TEST(ParseTest, AnAttributionMayBeWrappedOverFourLines) {
    const auto parsed = parse_email(email(
        "D", "a@x", kWinter,
        "Yes\n> On 15 January\n> 2026 at 10:02, Bo\n> Ash <bo@x>\n> wrote:\n> > Is it safe?"));
    ASSERT_EQ(parsed.messages.size(), 2U);
    EXPECT_EQ(parsed.messages[1].words, words("is it safe"));
}

TEST(ParseTest, AnswersBetweenQuotedLinesBelongToTheAuthor) {
    const auto parsed = parse_email(email("D", "a@x", kWinter,
                                          "See below\n\nOn 15 January 2026 at 10:02, Bo <bo@x> "
                                          "wrote:\n> Is it safe?\n\nNo.\n\n> Who knows?\n"));
    EXPECT_EQ(parsed.messages[0].words, words("see below no"));
    EXPECT_EQ(parsed.messages[1].words, words("is it safe who knows"));
}

TEST(ParseTest, OrdinarySentencesAreNotAttributions) {
    EXPECT_EQ(own_words("On Monday, he wrote:\nnothing").size(), 5U);
    EXPECT_EQ(own_words("-----Original Message-----\nno header here").size(), 5U);
}

TEST(ThreadTest, AnEmailRepeatedInFullPointsAtTheLastReply) {
    const auto first = std::string{"The wall moved 5 mm"};
    const auto second = quoting("Measure it again", "a@x", kWinter, first);
    const Corpus corpus{
        email("1", "a@x", kWinter, first), email("2", "b@x", kWinter + 600, second),
        email("3", "a@x", kWinter + 1200, quoting("Done", "b@x", kWinter + 600, second))};
    const auto report = analyse(corpus);
    EXPECT_EQ(report.contained_in[0], 2U);
    EXPECT_EQ(report.contained_in[1], 2U);
    EXPECT_FALSE(report.contained_in[2]);
    EXPECT_TRUE(report.altered.empty());
    EXPECT_TRUE(report.missing.empty());
}

TEST(ThreadTest, AnAttachmentKeepsAnEmailInTheReview) {
    Corpus corpus{
        email("1", "a@x", kWinter, "Photos attached"),
        email("2", "b@x", kWinter + 600, quoting("Thanks", "a@x", kWinter, "Photos attached"))};
    corpus[0].attachments = {"file1"};
    EXPECT_FALSE(analyse(corpus).contained_in[0]);
    corpus[1].attachments = {"file2", "file1"};
    EXPECT_EQ(analyse(corpus).contained_in[0], 1U);
}

TEST(ThreadTest, AChangedQuotationIsReportedAndBothEmailsAreKept) {
    const Corpus corpus{
        email("1", "a@x", kWinter, "The wall is not safe"),
        email("2", "b@x", kWinter + 600, quoting("Good news", "a@x", kWinter, "The wall is safe"))};
    const auto report = analyse(corpus);
    EXPECT_FALSE(report.contained_in[0]);
    ASSERT_EQ(report.altered.size(), 1U);
    EXPECT_EQ(report.altered[0].original, 0U);
    EXPECT_EQ(report.altered[0].quoted_in, 1U);
    EXPECT_TRUE(report.holds_unique_quote[1]);
}

TEST(ThreadTest, AChangePassedOnIsReportedOnceWhereItBegan) {
    const auto bad = quoting("Good news", "a@x", kWinter, "The wall is safe");
    const Corpus corpus{
        email("1", "a@x", kWinter, "The wall is not safe"),
        email("3", "c@x", kWinter + 1200, quoting("Great", "b@x", kWinter + 600, bad)),
        email("2", "b@x", kWinter + 600, bad)};
    const auto report = analyse(corpus);
    ASSERT_EQ(report.altered.size(), 1U);
    EXPECT_EQ(report.altered[0].quoted_in, 2U);
}

TEST(ThreadTest, MarksWrappingAndQuoteStyleAreNotChanges) {
    const Corpus corpus{email("1", "a@x", kWinter, "I don't think the wall is safe today"),
                        email("2", "b@x", kWinter + 600,
                              quoting("Why?", "a@x", kWinter,
                                      "I don\xE2\x80\x99t think the\nwall is safe   today"))};
    const auto report = analyse(corpus);
    EXPECT_TRUE(report.altered.empty());
    EXPECT_EQ(report.contained_in[0], 1U);
}

TEST(ThreadTest, AnEmailNobodyHandedOverIsReportedOnce) {
    const Corpus corpus{
        email("1", "b@x", kWinter + 600, quoting("No", "a@x", kWinter, "Can we hide this?")),
        email("2", "c@x", kWinter + 900, quoting("Never", "a@x", kWinter, "Can we hide this?"))};
    const auto report = analyse(corpus);
    ASSERT_EQ(report.missing.size(), 1U);
    EXPECT_EQ(report.missing[0].from, "a@x");
    EXPECT_EQ(report.missing[0].quoted_in, 0U);
    EXPECT_TRUE(report.holds_unique_quote[1]);
}

TEST(ThreadTest, SummerQuotationsUseUkTimeOrUtc) {
    const auto june = *parse_iso("2026-06-10T14:30:25Z");
    const Corpus uk{email("1", "a@x", june, "Hot today"),
                    email("2", "b@x", june + 600, quoting("Yes", "a@x", june, "Hot today"))};
    EXPECT_EQ(analyse(uk).contained_in[0], 1U);
    const Corpus utc{email("1", "a@x", june, "Hot today"),
                     email("2", "b@x", june + 600,
                           "Yes\nOn 10 June 2026 at 14:30, A <a@x> wrote:\n> Hot today")};
    EXPECT_EQ(analyse(utc).contained_in[0], 1U);
}

TEST(ThreadTest, AnEmailAnHourAwayIsNotMistakenForAMissingOne) {
    // The missing email was sent at 13:30 UTC, shown as 14:30. Another was sent at 14:30 UTC.
    const auto june = *parse_iso("2026-06-10T14:30:00Z");
    const Corpus corpus{
        email("1", "a@x", june, "Something else entirely"),
        email("2", "b@x", june + 600, quoting("Yes", "a@x", june - 3600, "The missing words"))};
    const auto report = analyse(corpus);
    EXPECT_TRUE(report.altered.empty());
    EXPECT_EQ(report.missing.size(), 1U);
}

TEST(ThreadTest, TheSameShortReplyAtAnotherTimeIsNotARepeat) {
    const Corpus corpus{
        email("1", "a@x", kWinter, "Agreed"),
        email("2", "b@x", kWinter + 9000, quoting("Ok", "a@x", kWinter + 6000, "Agreed"))};
    const auto report = analyse(corpus);
    EXPECT_FALSE(report.contained_in[0]);
    EXPECT_EQ(report.missing.size(), 1U);
}

}  // namespace
}  // namespace disclosure
