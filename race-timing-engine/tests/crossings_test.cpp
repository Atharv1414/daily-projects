#include "rt/crossings.hpp"

#include <gtest/gtest.h>

#include <cstdint>
#include <vector>

#include "fixtures.hpp"

namespace rt {
namespace {

CorrectedRead read_at(TagId tag, MatId mat, Millis time, std::int16_t rssi = -50) {
    CorrectedRead read;
    read.tag = tag;
    read.mat = mat;
    read.time_of_day = time;
    read.rssi_dbm = rssi;
    read.antenna = 1;
    return read;
}

TEST(Crossings, ManyReadsUnderTheGantryBecomeOneCrossing) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    for (int index = 0; index < 12; ++index) {
        collector.add(read_at(1, 1, testing::at(0, 10) + index * 120));
    }
    const std::vector<Split> closed = collector.flush();
    ASSERT_EQ(closed.size(), 1U);
    EXPECT_EQ(closed[0].reads, 12);
    EXPECT_EQ(collector.crossings(), 1U);
}

TEST(Crossings, TheLineIsCrossedAtTheFirstRead) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    collector.add(read_at(1, 1, testing::at(0, 10), -62));
    collector.add(read_at(1, 1, testing::at(0, 11), -41));  // Strongest, a second later.
    collector.add(read_at(1, 1, testing::at(0, 12), -55));
    const std::vector<Split> closed = collector.flush();
    ASSERT_EQ(closed.size(), 1U);
    EXPECT_EQ(closed[0].time_of_day, testing::at(0, 10));
    EXPECT_EQ(closed[0].best_rssi_dbm, -41);
}

TEST(Crossings, ReadsArrivingOutOfOrderStillGiveTheEarliestTime) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    collector.add(read_at(1, 1, testing::at(0, 14)));
    collector.add(read_at(1, 1, testing::at(0, 12)));
    collector.add(read_at(1, 1, testing::at(0, 13)));
    const std::vector<Split> closed = collector.flush();
    ASSERT_EQ(closed.size(), 1U);
    EXPECT_EQ(closed[0].time_of_day, testing::at(0, 12));
    EXPECT_EQ(closed[0].reads, 3);
}

TEST(Crossings, ReadsBeyondTheWindowAreASecondCrossing) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    collector.add(read_at(1, 1, testing::at(0, 10)));
    const std::vector<Split> closed = collector.add(read_at(1, 1, testing::at(40, 0)));
    ASSERT_EQ(closed.size(), 1U);  // The first crossing closes when a much later read arrives.
    EXPECT_EQ(closed[0].time_of_day, testing::at(0, 10));
    const std::vector<Split> rest = collector.flush();
    ASSERT_EQ(rest.size(), 1U);
    EXPECT_EQ(rest[0].time_of_day, testing::at(40, 0));
    EXPECT_EQ(collector.by_tag().at(1).size(), 2U);
}

TEST(Crossings, AReadAfterTheCrossingWasPublishedIsCountedNotApplied) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    collector.add(read_at(1, 1, testing::at(0, 10)));
    collector.add(read_at(1, 1, testing::at(40, 0)));  // Closes the first crossing.
    const std::vector<Split> late = collector.add(read_at(1, 1, testing::at(0, 11)));
    EXPECT_TRUE(late.empty());
    EXPECT_EQ(collector.late_reads(), 1U);
    collector.flush();
    EXPECT_EQ(collector.by_tag().at(1).size(), 2U);
}

TEST(Crossings, EachMatIsClusteredSeparately) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    collector.add(read_at(1, 1, testing::at(0, 10)));
    collector.add(read_at(1, 3, testing::at(20, 0)));
    collector.add(read_at(1, 4, testing::at(42, 0)));
    collector.flush();
    const std::vector<Split>& splits = collector.by_tag().at(1);
    ASSERT_EQ(splits.size(), 3U);
    EXPECT_EQ(splits[0].mat, 1);
    EXPECT_EQ(splits[1].mat, 3);
    EXPECT_EQ(splits[2].mat, 4);
}

TEST(Crossings, CrossingsPerTagStayInTimeOrder) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    collector.add(read_at(1, 4, testing::at(42, 0)));
    collector.add(read_at(1, 1, testing::at(0, 10)));
    collector.add(read_at(1, 3, testing::at(20, 0)));
    collector.flush();
    const std::vector<Split>& splits = collector.by_tag().at(1);
    ASSERT_EQ(splits.size(), 3U);
    EXPECT_LT(splits[0].time_of_day, splits[1].time_of_day);
    EXPECT_LT(splits[1].time_of_day, splits[2].time_of_day);
}

TEST(Crossings, ReadsFromAMatTheCourseDoesNotHaveAreCounted) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    const std::vector<Split> closed = collector.add(read_at(1, 99, testing::at(5, 0)));
    EXPECT_TRUE(closed.empty());
    EXPECT_EQ(collector.unknown_mat_reads(), 1U);
    EXPECT_EQ(collector.crossings(), 0U);
}

TEST(Crossings, CountsEveryReadItWasOffered) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    for (int index = 0; index < 5; ++index) {
        collector.add(read_at(1, 1, testing::at(0, 10) + index * 100));
    }
    collector.add(read_at(2, 99, testing::at(0, 10)));
    EXPECT_EQ(collector.reads_seen(), 6U);
}

TEST(Crossings, FlushingTwiceDoesNotInventCrossings) {
    const Course course = testing::small_course();
    CrossingCollector collector(course);
    collector.add(read_at(1, 1, testing::at(0, 10)));
    EXPECT_EQ(collector.flush().size(), 1U);
    EXPECT_TRUE(collector.flush().empty());
    EXPECT_EQ(collector.crossings(), 1U);
}

}  // namespace
}  // namespace rt
