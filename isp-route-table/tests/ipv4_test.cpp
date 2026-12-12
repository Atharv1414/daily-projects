#include "rte/ipv4.hpp"

#include <gtest/gtest.h>

namespace rte {
namespace {

TEST(Ipv4, ParsesAndFormatsRoundTrip) {
    const auto addr = parse_addr("203.0.113.42");
    ASSERT_TRUE(addr.ok());
    EXPECT_EQ(*addr, make_addr(203, 0, 113, 42));
    EXPECT_EQ(format_addr(*addr), "203.0.113.42");
    EXPECT_EQ(format_addr(0), "0.0.0.0");
    EXPECT_EQ(format_addr(~Addr{0}), "255.255.255.255");
}

class BadAddress : public ::testing::TestWithParam<const char*> {};

TEST_P(BadAddress, IsRejected) { EXPECT_FALSE(parse_addr(GetParam()).ok()) << GetParam(); }

INSTANTIATE_TEST_SUITE_P(Malformed, BadAddress,
                         ::testing::Values("", "1.2.3", "1.2.3.4.5", "256.1.1.1", "1.2.3.-4",
                                           "01.2.3.4", "1..3.4", "a.b.c.d", "1.2.3.4 ",
                                           "1.2.3.1000"));

TEST(Ipv4, MaskEdges) {
    EXPECT_EQ(mask_for(0), 0U);
    EXPECT_EQ(mask_for(8), 0xFF000000U);
    EXPECT_EQ(mask_for(24), 0xFFFFFF00U);
    EXPECT_EQ(mask_for(32), 0xFFFFFFFFU);
}

TEST(Ipv4, PrefixParsingIsStrictAboutHostBits) {
    const auto ok = parse_prefix("81.2.64.0/20");
    ASSERT_TRUE(ok.ok());
    EXPECT_EQ(ok->length, 20);
    EXPECT_EQ(format_prefix(*ok), "81.2.64.0/20");
    EXPECT_FALSE(parse_prefix("81.2.64.1/20").ok());
    EXPECT_FALSE(parse_prefix("81.2.64.0/33").ok());
    EXPECT_FALSE(parse_prefix("81.2.64.0").ok());
    EXPECT_FALSE(parse_prefix("81.2.64.0/").ok());
    EXPECT_TRUE(parse_prefix("0.0.0.0/0").ok());
    EXPECT_TRUE(parse_prefix("198.51.100.7/32").ok());
}

TEST(Ipv4, ContainmentAndRange) {
    const auto p = make_prefix(make_addr(91, 210, 0, 0), 16);
    EXPECT_TRUE(p.contains(make_addr(91, 210, 255, 255)));
    EXPECT_FALSE(p.contains(make_addr(91, 211, 0, 0)));
    EXPECT_TRUE(p.contains(make_prefix(make_addr(91, 210, 4, 0), 24)));
    EXPECT_FALSE(make_prefix(make_addr(91, 210, 4, 0), 24).contains(p));
    EXPECT_EQ(p.last(), make_addr(91, 210, 255, 255));
    EXPECT_EQ(make_prefix(make_addr(91, 210, 77, 3), 16), p);  // host bits cleared
}

}  // namespace
}  // namespace rte
