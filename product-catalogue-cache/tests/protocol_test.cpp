#include "pcc/protocol.hpp"

#include <gtest/gtest.h>

namespace {

using namespace pcc;

TEST(Parse, GetIsCaseInsensitive) {
    const auto parsed = parse_command("get sku-1");
    ASSERT_TRUE(parsed.ok());
    EXPECT_EQ(std::get<command::Get>(*parsed.command).key, "sku-1");
}

TEST(Parse, SetValueKeepsInnerSpaces) {
    const auto parsed = parse_command(R"(SET sku-1 {"name": "Oak table"})");
    ASSERT_TRUE(parsed.ok());
    const auto& set = std::get<command::Set>(*parsed.command);
    EXPECT_EQ(set.value, R"({"name": "Oak table"})");
    EXPECT_FALSE(set.ttl_ms);
}

TEST(Parse, SetexReadsTtl) {
    const auto parsed = parse_command("SETEX sku-1 30000 cached");
    ASSERT_TRUE(parsed.ok());
    EXPECT_EQ(std::get<command::Set>(*parsed.command).ttl_ms, 30'000U);
}

struct BadLine {
    const char* line;
    const char* error_fragment;
};

class ParseErrors : public ::testing::TestWithParam<BadLine> {};

TEST_P(ParseErrors, ReportsAHelpfulReason) {
    const auto parsed = parse_command(GetParam().line);
    ASSERT_FALSE(parsed.ok());
    EXPECT_NE(parsed.error.find(GetParam().error_fragment), std::string::npos) << parsed.error;
}

INSTANTIATE_TEST_SUITE_P(
    Lines, ParseErrors,
    ::testing::Values(BadLine{"", "empty"}, BadLine{"   ", "empty"}, BadLine{"GET", "needs a key"},
                      BadLine{"GET a b", "exactly one key"}, BadLine{"SET a", "needs a value"},
                      BadLine{"SETEX a abc v", "positive TTL"},
                      BadLine{"SETEX a 0 v", "positive TTL"}, BadLine{"STATS now", "no arguments"},
                      BadLine{"FLUSHALL", "unknown command"}),
    [](const auto& param_info) { return "case" + std::to_string(param_info.index); });

TEST(Execute, FullConversation) {
    ShardedCache cache(CacheConfig{});
    const auto run = [&](std::string_view line) {
        const auto parsed = parse_command(line);
        return parsed.ok() ? execute(cache, *parsed.command) : "-ERR " + parsed.error;
    };
    EXPECT_EQ(run("GET sku-1"), "(nil)");
    EXPECT_EQ(run("SET sku-1 hello world"), "+OK");
    EXPECT_EQ(run("GET sku-1"), "$hello world");
    EXPECT_EQ(run("TTL sku-1"), ":-1");
    EXPECT_EQ(run("TTL sku-2"), ":-2");
    EXPECT_EQ(run("DEL sku-1"), ":1");
    EXPECT_EQ(run("DEL sku-1"), ":0");
    EXPECT_EQ(run("QUIT"), "+BYE");
    const std::string stats = run("STATS");
    EXPECT_NE(stats.find("hits 1\n"), std::string::npos);
    EXPECT_NE(stats.find("misses 1\n"), std::string::npos);
    EXPECT_EQ(stats.substr(stats.size() - 3), "END");
}

TEST(Execute, OversizeValueGivesAnError) {
    CacheConfig config;
    config.max_value_bytes = 4;
    ShardedCache cache(config);
    const auto parsed = parse_command("SET k 12345");
    EXPECT_EQ(execute(cache, *parsed.command), "-ERR value larger than 4 bytes");
}

TEST(Execute, InvalidKeyBecomesAnErrorReply) {
    ShardedCache cache(CacheConfig{});
    const command::Get get{std::string(300, 'x')};
    EXPECT_EQ(execute(cache, Command{get}).rfind("-ERR key must be", 0), 0U);
}

}  // namespace
