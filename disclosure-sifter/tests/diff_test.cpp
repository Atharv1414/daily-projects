#include "disclosure/diff.hpp"

#include <gtest/gtest.h>

#include <random>

namespace disclosure {
namespace {

using Words = std::vector<std::string>;

Words replay(const std::vector<DiffRun>& runs, Change skip) {
    Words out;
    for (const auto& run : runs) {
        if (run.change != skip) out.insert(out.end(), run.words.begin(), run.words.end());
    }
    return out;
}

std::size_t edits(const std::vector<DiffRun>& runs) {
    std::size_t count = 0;
    for (const auto& run : runs) count += run.change == Change::kKeep ? 0 : run.words.size();
    return count;
}

/// The same answer worked out the slow, obvious way.
std::size_t edits_by_table(const Words& a, const Words& b) {
    std::vector<std::vector<std::size_t>> cost(a.size() + 1,
                                               std::vector<std::size_t>(b.size() + 1));
    for (std::size_t i = 0; i <= a.size(); ++i) {
        for (std::size_t j = 0; j <= b.size(); ++j) {
            if (i == 0 || j == 0) {
                cost[i][j] = i + j;
            } else if (a[i - 1] == b[j - 1]) {
                cost[i][j] = cost[i - 1][j - 1];
            } else {
                cost[i][j] = 1 + std::min(cost[i - 1][j], cost[i][j - 1]);
            }
        }
    }
    return cost[a.size()][b.size()];
}

TEST(DiffTest, ShowsAnInsertedNot) {
    const auto runs = diff_words({"it", "is", "safe"}, {"it", "is", "not", "safe"});
    EXPECT_EQ(render_diff(runs), "it is {+not+} safe");
}

TEST(DiffTest, EmptySides) {
    EXPECT_TRUE(diff_words({}, {}).empty());
    EXPECT_EQ(render_diff(diff_words({}, {"a"})), "{+a+}");
    EXPECT_EQ(render_diff(diff_words({"a"}, {})), "[-a-]");
}

TEST(DiffTest, ShortensLongUnchangedStretches) {
    const Words before{"a", "b", "c", "d", "e", "f", "1", "g", "h", "i", "j"};
    auto after = before;
    after[6] = "2";
    EXPECT_EQ(render_diff(diff_words(before, after), 2), "... e f [-1-] {+2+} g h ...");
}

TEST(DiffTest, RandomTextsRebuildBothSidesWithTheFewestEdits) {
    std::mt19937 random{11};
    for (int round = 0; round < 400; ++round) {
        Words a(random() % 14);
        Words b(random() % 14);
        for (auto& w : a) w = std::string(1, static_cast<char>('a' + random() % 4));
        for (auto& w : b) w = std::string(1, static_cast<char>('a' + random() % 4));
        const auto runs = diff_words(a, b);
        EXPECT_EQ(replay(runs, Change::kAdd), a);
        EXPECT_EQ(replay(runs, Change::kRemove), b);
        EXPECT_EQ(edits(runs), edits_by_table(a, b));
    }
}

TEST(DiffTest, OverTheLimitItIsStillCorrect) {
    const Words a{"same", "1", "2", "3", "end"};
    const Words b{"same", "4", "2", "5", "end"};
    const auto runs = diff_words(a, b, 1);
    EXPECT_EQ(replay(runs, Change::kAdd), a);
    EXPECT_EQ(replay(runs, Change::kRemove), b);
}

}  // namespace
}  // namespace disclosure
