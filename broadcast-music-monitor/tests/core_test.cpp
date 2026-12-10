#include "bmm/core.hpp"

#include <gtest/gtest.h>

#include <atomic>
#include <stdexcept>
#include <string>

namespace bmm {
namespace {

TEST(Format, ClockTimeAndPounds) {
    EXPECT_EQ(clock_time(0), "00:00:00");
    EXPECT_EQ(clock_time(3725.9), "01:02:05");
    EXPECT_EQ(clock_time(-3), "00:00:00");
    EXPECT_EQ(pounds(5), "£0.05");
    EXPECT_EQ(pounds(123456789), "£1,234,567.89");
    EXPECT_EQ(pounds(-100000), "-£1,000.00");
}

TEST(Format, CsvFieldsAreQuotedOnlyWhenNeeded) {
    EXPECT_EQ(csv_field("Paper Rivers"), "Paper Rivers");
    EXPECT_EQ(csv_field("Rivers, Paper"), "\"Rivers, Paper\"");
    EXPECT_EQ(csv_field("7\" mix"), "\"7\"\" mix\"");
}

TEST(Crc32, MatchesThePublishedCheckValue) {
    const std::string text = "123456789";
    const std::vector<unsigned char> bytes(text.begin(), text.end());
    EXPECT_EQ(crc32(bytes.data(), bytes.size()), 0xCBF43926U);
}

TEST(ParallelFor, VisitsEveryItemOnce) {
    for (const unsigned threads : {1U, 3U, 16U}) {
        std::vector<std::atomic<int>> seen(101);
        parallel_for(seen.size(), threads, [&](std::size_t i) { ++seen[i]; });
        for (const auto& s : seen) EXPECT_EQ(s.load(), 1);
    }
    parallel_for(0, 4, [](std::size_t) { FAIL() << "nothing to do"; });
}

TEST(ParallelFor, RethrowsTheFirstFailure) {
    const auto body = [](std::size_t i) {
        if (i == 5) throw std::runtime_error("item five");
    };
    EXPECT_THROW(parallel_for(50, 4, body), std::runtime_error);
    EXPECT_THROW(parallel_for(50, 1, body), std::runtime_error);
}

TEST(Result, HoldsAValueOrAnError) {
    const Result<int> good(4);
    const Result<int> bad(Error{"no"});
    EXPECT_TRUE(good.ok());
    EXPECT_EQ(good.value(), 4);
    EXPECT_FALSE(bad);
    EXPECT_EQ(bad.error(), "no");
}

}  // namespace
}  // namespace bmm
