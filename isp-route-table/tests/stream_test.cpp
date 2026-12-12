#include <gtest/gtest.h>

#include <sstream>

#include "rte/update_stream.hpp"

namespace rte {
namespace {

TEST(Stream, ParsesAnAnnouncement) {
    const auto e = parse_event("12.500|A|2|81.2.64.0/20|192.0.2.10|64498 65540 4200000001|0|20|i");
    ASSERT_TRUE(e.ok()) << e.error().message;
    EXPECT_DOUBLE_EQ(e->time, 12.5);
    EXPECT_EQ(e->kind, Event::Kind::Announce);
    EXPECT_EQ(e->peer, 2U);
    EXPECT_EQ(format_prefix(e->prefix), "81.2.64.0/20");
    EXPECT_EQ(e->attrs.as_path, (std::vector<Asn>{64498, 65540, 4200000001U}));
    EXPECT_EQ(e->attrs.med, 20U);
    EXPECT_EQ(e->attrs.origin, Origin::Igp);
}

TEST(Stream, ParsesWithdrawalsAndSessionEvents) {
    const auto w = parse_event("1|W|1|81.2.0.0/16");
    ASSERT_TRUE(w.ok());
    EXPECT_EQ(w->kind, Event::Kind::Withdraw);
    const auto d = parse_event("3600.000|DOWN|2\r");
    ASSERT_TRUE(d.ok());
    EXPECT_EQ(d->kind, Event::Kind::PeerDown);
    EXPECT_EQ(parse_event("3645|UP|2")->kind, Event::Kind::PeerUp);
}

TEST(Stream, FormatRoundTrips) {
    const std::string line = "7.250|A|3|91.210.4.0/24|198.51.100.12|64499 4200000077|0|0|?";
    const auto e = parse_event(line);
    ASSERT_TRUE(e.ok());
    EXPECT_EQ(format_event(*e), line);
    const auto again = parse_event(format_event(*e));
    ASSERT_TRUE(again.ok());
    EXPECT_EQ(again->attrs, e->attrs);
}

class BadLines : public ::testing::TestWithParam<const char*> {};

TEST_P(BadLines, AreRejectedWithAReason) {
    const auto e = parse_event(GetParam());
    ASSERT_FALSE(e.ok()) << GetParam();
    EXPECT_FALSE(e.error().message.empty());
}

INSTANTIATE_TEST_SUITE_P(Malformed, BadLines,
                         ::testing::Values("", "1|A", "x|W|1|81.2.0.0/16", "1|Z|1|81.2.0.0/16",
                                           "1|W|one|81.2.0.0/16", "1|W|1|81.2.0.1/16",
                                           "1|W|1|81.2.0.0/16|extra",
                                           "1|A|1|81.2.0.0/16|192.0.2.1|64497|0|0",
                                           "1|A|1|81.2.0.0/16|192.0.2|64497|0|0|i",
                                           "1|A|1|81.2.0.0/16|192.0.2.1|64497 x|0|0|i",
                                           "1|A|1|81.2.0.0/16|192.0.2.1|64497|-1|0|i",
                                           "1|A|1|81.2.0.0/16|192.0.2.1|64497|0|0|z",
                                           "1|DOWN|1|extra"));

TEST(Stream, ReaderSkipsCommentsAndReportsBadLines) {
    std::istringstream in(
        "# header\n"
        "\n"
        "0|A|1|81.2.0.0/16|192.0.2.2|64497 9|0|0|i\n"
        "1|W|1|not-a-prefix\n"
        "2|W|1|81.2.0.0/16\n");
    const auto report = read_events(in);
    EXPECT_EQ(report.lines, 5U);
    EXPECT_EQ(report.skipped, 2U);
    EXPECT_EQ(report.events.size(), 2U);
    EXPECT_EQ(report.error_count, 1U);
    ASSERT_EQ(report.errors.size(), 1U);
    EXPECT_NE(report.errors[0].find("line 4"), std::string::npos);
}

TEST(Stream, WriteThenReadPreservesEvents) {
    std::vector<Event> events(3);
    events[0].time = 1;
    events[0].peer = 1;
    events[0].prefix = make_prefix(make_addr(81, 2, 0, 0), 16);
    events[0].attrs.as_path = {64497, 9};
    events[0].attrs.next_hop = make_addr(192, 0, 2, 2);
    events[1].time = 2;
    events[1].kind = Event::Kind::Withdraw;
    events[1].peer = 1;
    events[1].prefix = events[0].prefix;
    events[2].time = 3;
    events[2].kind = Event::Kind::PeerDown;
    events[2].peer = 1;
    std::stringstream buffer;
    write_events(buffer, events);
    const auto report = read_events(buffer);
    ASSERT_EQ(report.events.size(), 3U);
    EXPECT_EQ(report.error_count, 0U);
    for (std::size_t i = 0; i < 3; ++i) {
        EXPECT_EQ(format_event(report.events[i]), format_event(events[i]));
    }
}

}  // namespace
}  // namespace rte
