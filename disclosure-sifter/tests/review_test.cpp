#include "disclosure/review.hpp"

#include <gtest/gtest.h>

#include <set>

#include "disclosure/generator.hpp"
#include "disclosure/text.hpp"
#include "support.hpp"

namespace disclosure {
namespace {

using test::email;
using test::kWinter;
using test::quoting;
using test::text_about;

TEST(ReviewTest, AnEmptyCollectionIsFine) { EXPECT_TRUE(review({}, {}).decisions.empty()); }

TEST(ReviewTest, CopiesFromOtherMailboxesAreSkipped) {
    Corpus corpus{email("1", "A <a@x>", kWinter, "Hello there"),
                  email("2", "a@x", kWinter, "Hello   there\n")};
    corpus[0].to = {"b@x", "c@x"};
    corpus[1].to = {"C@x", "b@x"};
    EXPECT_EQ(review(corpus, {}).decisions[1].action, Action::kSkipCopy);
    corpus[1].attachments = {"file"};
    EXPECT_EQ(review(corpus, {}).decisions[1].action, Action::kRead);
}

TEST(ReviewTest, ASmallRedraftIsReadAsChanges) {
    const Corpus corpus{email("1", "a@x", kWinter, text_about(1) + text_about(2)),
                        email("2", "a@x", kWinter + 60, text_about(1) + text_about(2) + "extra"),
                        email("3", "a@x", kWinter + 90, text_about(3))};
    const auto result = review(corpus, {});
    EXPECT_EQ(result.decisions[0].action, Action::kRead);
    EXPECT_EQ(result.decisions[1].action, Action::kReadChanges);
    EXPECT_EQ(result.decisions[1].because_of, 0U);
    EXPECT_GE(result.decisions[1].similarity, 0.75);
    EXPECT_EQ(result.decisions[2].action, Action::kRead);
}

TEST(ReviewTest, ASimilarEmailWithItsOwnAttachmentIsReadInFull) {
    Corpus corpus{email("1", "a@x", kWinter, text_about(1)),
                  email("2", "a@x", kWinter + 60, text_about(1))};
    EXPECT_EQ(review(corpus, {}).decisions[1].action, Action::kReadChanges);
    corpus[1].attachments = {"invoice"};
    EXPECT_EQ(review(corpus, {}).decisions[1].action, Action::kRead);
}

TEST(ReviewTest, ASimilarEmailQuotingAMissingOneIsReadInFull) {
    const Corpus corpus{email("1", "a@x", kWinter, text_about(1)),
                        email("2", "a@x", kWinter + 60,
                              quoting(text_about(1), "gone@x", kWinter - 600, "Shred it"))};
    EXPECT_EQ(review(corpus, {}).decisions[1].action, Action::kRead);
}

TEST(ReviewTest, ShortRepliesAreAlwaysRead) {
    const Corpus corpus{email("1", "a@x", kWinter, "Agreed."),
                        email("2", "a@x", kWinter + 60, "Agreed.")};
    const auto result = review(corpus, {});
    EXPECT_EQ(result.count(Action::kRead), 2U);
    EXPECT_EQ(result.too_short, 2U);
}

TEST(ReviewTest, ASharedLegalNoticeDoesNotMakeEmailsSimilar) {
    Corpus corpus;
    for (int i = 0; i < 80; ++i) {
        corpus.push_back(email(std::to_string(i), "a@x", kWinter + i * 60,
                               text_about(i + 10) + text_about(1) + text_about(2) + text_about(3) +
                                   text_about(4) + text_about(5) + text_about(6) + text_about(7) +
                                   text_about(8)));
    }
    EXPECT_EQ(review(corpus, {}).count(Action::kReadChanges), 0U);
    ReviewSettings keep;
    keep.boilerplate_share = 2.0;
    EXPECT_GT(review(corpus, keep).count(Action::kReadChanges), 70U);
}

TEST(CodingTest, CopiesCodedDifferentlyConflict) {
    Corpus corpus{email("1", "a@x", kWinter, "Advice"), email("2", "a@x", kWinter, "Advice"),
                  email("3", "a@x", kWinter, "Advice")};
    corpus[1].coding = "privileged";
    corpus[2].coding = "disclose";
    const auto result = review(corpus, {});
    ASSERT_EQ(result.conflicts.size(), 1U);
    EXPECT_EQ(result.conflicts[0].privileged, 1U);
    EXPECT_EQ(result.conflicts[0].disclosed, 2U);
}

TEST(CodingTest, PrivilegedInsideDisclosedConflictsButNotTheReverse) {
    Corpus corpus{email("1", "a@x", kWinter, "Advice"),
                  email("2", "b@x", kWinter + 600, quoting("Hm", "a@x", kWinter, "Advice"))};
    corpus[0].coding = "privileged";
    corpus[1].coding = "disclose";
    EXPECT_EQ(review(corpus, {}).conflicts.size(), 1U);
    std::swap(corpus[0].coding, corpus[1].coding);
    EXPECT_TRUE(review(corpus, {}).conflicts.empty());
}

TEST(SettingsTest, NonsenseIsRefused) {
    ReviewSettings settings;
    settings.threshold = 0.0;
    EXPECT_THROW((void)review({}, settings), std::invalid_argument);
    settings = {};
    settings.shingle_width = 0;
    EXPECT_THROW((void)review({}, settings), std::invalid_argument);
    settings = {};
    settings.boilerplate_share = 0.0;
    EXPECT_THROW((void)review({}, settings), std::invalid_argument);
}

class WholeReviewTest : public ::testing::TestWithParam<std::uint64_t> {};

TEST_P(WholeReviewTest, FindsExactlyWhatWasPlanted) {
    const auto made = generate_corpus(2500, GetParam());
    const auto result = review(made.documents, {});
    EXPECT_EQ(result.count(Action::kSkipCopy), made.truth.copies);

    using Message = PlantedTruth::Message;
    const auto key = [&](DocIndex i) {
        return Message{normalise_address(made.documents[i].from), made.documents[i].sent};
    };
    std::set<Message> repeated;
    for (DocIndex i = 0; i < result.decisions.size(); ++i) {
        if (result.decisions[i].action == Action::kSkipInLater) repeated.insert(key(i));
    }
    EXPECT_EQ(repeated, made.truth.repeated);
    std::set<Message> altered;
    for (const auto& a : result.altered) altered.insert(key(a.original));
    EXPECT_EQ(altered, made.truth.altered);
    EXPECT_EQ(result.missing.size(), made.truth.missing.size());
}

TEST_P(WholeReviewTest, EverySkippedEmailLeadsToOneThatIsRead) {
    const auto made = generate_corpus(1500, GetParam());
    const auto result = review(made.documents, {});
    for (const auto& decision : result.decisions) {
        auto at = decision;
        int steps = 0;
        while (at.action != Action::kRead && steps < 5) {
            at = result.decisions[at.because_of];
            ++steps;
        }
        EXPECT_EQ(at.action, Action::kRead);
    }
}

TEST_P(WholeReviewTest, ThreadsDoNotChangeTheAnswer) {
    const auto made = generate_corpus(1500, GetParam());
    ReviewSettings settings;
    const auto one = review(made.documents, settings);
    settings.threads = 6;
    const auto six = review(made.documents, settings);
    EXPECT_EQ(one.conflicts.size(), six.conflicts.size());
    for (std::size_t i = 0; i < one.decisions.size(); ++i) {
        EXPECT_EQ(one.decisions[i].action, six.decisions[i].action);
        EXPECT_EQ(one.decisions[i].because_of, six.decisions[i].because_of);
    }
}

INSTANTIATE_TEST_SUITE_P(Seeds, WholeReviewTest, ::testing::Values(1, 2, 3, 42));

TEST(GeneratorTest, TheSameSeedGivesTheSameCollection) {
    const auto a = generate_corpus(500, 9).documents;
    const auto b = generate_corpus(500, 9).documents;
    ASSERT_EQ(a.size(), 500U);
    for (std::size_t i = 0; i < a.size(); ++i) EXPECT_EQ(a[i].body, b[i].body);
    // Fixed so that a compiler or library that behaves differently is noticed.
    EXPECT_NE(a[0].body, generate_corpus(500, 10).documents[0].body);
}

}  // namespace
}  // namespace disclosure
