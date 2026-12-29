#include "rt/pipeline.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <thread>
#include <vector>

#include "fixtures.hpp"
#include "rt/rng.hpp"

namespace rt {
namespace {

std::unordered_map<MatId, ClockModel> identity_clocks(const Course& course) {
    std::unordered_map<MatId, ClockModel> clocks;
    for (const Mat& mat : course.mats) {
        const std::vector<SyncSample> samples{SyncSample{0, 0},
                                              SyncSample{kMillisPerHour, kMillisPerHour}};
        clocks.emplace(mat.id, ClockModel::fit(samples));
    }
    return clocks;
}

/// A small field with every runner crossing every mat, several reads at a time.
std::vector<TagRead> make_reads(const Course& course, const std::vector<Entrant>& entrants,
                                std::uint64_t seed = 7) {
    Rng rng(seed);
    std::vector<TagRead> reads;
    for (const Entrant& entrant : entrants) {
        Millis time = testing::at(0, 0) + static_cast<Millis>(rng.below(600)) * kMillisPerSecond;
        for (const Mat& mat : course.mats) {
            for (int index = 0; index < 6; ++index) {
                TagRead read;
                read.tag = entrant.tag;
                read.mat = mat.id;
                read.antenna = static_cast<std::uint8_t>(index % 4);
                read.rssi_dbm = static_cast<std::int16_t>(-60 + index);
                read.device_time = time + index * 150;
                reads.push_back(read);
            }
            time += 12 * kMillisPerMinute;
        }
    }
    return reads;
}

TEST(Pipeline, BuildsOneCrossingPerMatPerRunner) {
    const Course course = testing::small_course();
    std::vector<Entrant> entrants;
    for (std::uint32_t index = 0; index < 50; ++index) {
        entrants.push_back(testing::runner(1000 + index, index + 1));
    }
    const std::vector<TagRead> reads = make_reads(course, entrants);

    IngestPipeline pipeline(course, identity_clocks(course), entrants, 4, 256);
    pipeline.submit(reads);
    const auto crossings = pipeline.finish();

    EXPECT_EQ(crossings.size(), entrants.size());
    for (const auto& [tag, splits] : crossings) {
        EXPECT_EQ(splits.size(), course.mats.size()) << "tag " << tag;
    }
    const PipelineStats stats = pipeline.stats();
    EXPECT_EQ(stats.reads_accepted, reads.size());
    EXPECT_EQ(stats.crossings, entrants.size() * course.mats.size());
}

TEST(Pipeline, TheNumberOfWorkersDoesNotChangeTheAnswer) {
    const Course course = testing::small_course();
    std::vector<Entrant> entrants;
    for (std::uint32_t index = 0; index < 120; ++index) {
        entrants.push_back(testing::runner(1000 + index, index + 1));
    }
    const std::vector<TagRead> reads = make_reads(course, entrants, 11);

    std::unordered_map<TagId, std::vector<Split>> first;
    for (const std::size_t workers : {std::size_t{1}, std::size_t{3}, std::size_t{8}}) {
        IngestPipeline pipeline(course, identity_clocks(course), entrants, workers, 64);
        pipeline.submit(reads);
        const auto crossings = pipeline.finish();
        if (first.empty()) {
            first = crossings;
            continue;
        }
        ASSERT_EQ(crossings.size(), first.size());
        for (const auto& [tag, splits] : crossings) {
            ASSERT_EQ(splits.size(), first.at(tag).size());
            for (std::size_t index = 0; index < splits.size(); ++index) {
                EXPECT_EQ(splits[index].time_of_day, first.at(tag)[index].time_of_day);
                EXPECT_EQ(splits[index].mat, first.at(tag)[index].mat);
            }
        }
    }
}

TEST(Pipeline, ATinyQueueMakesTheFeedWaitRatherThanGrow) {
    const Course course = testing::small_course();
    std::vector<Entrant> entrants;
    for (std::uint32_t index = 0; index < 200; ++index) {
        entrants.push_back(testing::runner(1000 + index, index + 1));
    }
    const std::vector<TagRead> reads = make_reads(course, entrants, 3);

    IngestPipeline pipeline(course, identity_clocks(course), entrants, 2, 4);
    pipeline.submit(reads);
    const auto crossings = pipeline.finish();
    const PipelineStats stats = pipeline.stats();

    EXPECT_EQ(crossings.size(), entrants.size());
    EXPECT_LE(stats.deepest_queue, 4U);
    EXPECT_GT(stats.back_pressure_waits, 0U);
}

TEST(Pipeline, ChipsThatAreNotInTheEntryListAreCountedAndIgnored) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{testing::runner(1, 101)};
    std::vector<TagRead> reads = make_reads(course, entrants);
    TagRead stranger;
    stranger.tag = 999999;
    stranger.mat = 1;
    stranger.device_time = testing::at(1, 0);
    reads.push_back(stranger);

    IngestPipeline pipeline(course, identity_clocks(course), entrants, 2, 64);
    pipeline.submit(reads);
    const auto crossings = pipeline.finish();
    EXPECT_EQ(crossings.size(), 1U);
    EXPECT_EQ(pipeline.stats().reads_unknown_tag, 1U);
}

TEST(Pipeline, ReadsForAMatThatIsNotOnTheCourseAreCounted) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{testing::runner(1, 101)};
    std::vector<TagRead> reads;
    TagRead read;
    read.tag = 1;
    read.mat = 77;
    read.device_time = testing::at(1, 0);
    reads.push_back(read);

    IngestPipeline pipeline(course, identity_clocks(course), entrants, 1, 8);
    pipeline.submit(reads);
    pipeline.finish();
    EXPECT_EQ(pipeline.stats().reads_unknown_mat, 1U);
}

TEST(Pipeline, SubmittingInManySmallBatchesGivesTheSameResult) {
    const Course course = testing::small_course();
    std::vector<Entrant> entrants;
    for (std::uint32_t index = 0; index < 40; ++index) {
        entrants.push_back(testing::runner(1000 + index, index + 1));
    }
    const std::vector<TagRead> reads = make_reads(course, entrants, 5);

    IngestPipeline whole(course, identity_clocks(course), entrants, 2, 128);
    whole.submit(reads);
    const auto expected = whole.finish();

    IngestPipeline pieces(course, identity_clocks(course), entrants, 2, 128);
    for (std::size_t index = 0; index < reads.size(); index += 7) {
        const std::size_t count = std::min<std::size_t>(7, reads.size() - index);
        pieces.submit(std::span<const TagRead>(reads.data() + index, count));
    }
    const auto actual = pieces.finish();

    ASSERT_EQ(actual.size(), expected.size());
    for (const auto& [tag, splits] : actual) {
        ASSERT_EQ(splits.size(), expected.at(tag).size());
        for (std::size_t index = 0; index < splits.size(); ++index) {
            EXPECT_EQ(splits[index].time_of_day, expected.at(tag)[index].time_of_day);
        }
    }
}

TEST(Pipeline, ClocksThatCannotBeFittedAreReportedForReview) {
    const Course course = testing::small_course();
    const std::vector<Entrant> entrants{testing::runner(1, 101)};
    std::unordered_map<MatId, ClockModel> clocks = identity_clocks(course);
    // A box whose pulses are scattered by seconds: no small number of lines describes it.
    const std::array<Millis, 10> scatter{2500,  -2100, 3000,  -2700, 1900,
                                         -3100, 2300,  -1800, 2800,  -2500};
    std::vector<SyncSample> broken;
    for (std::size_t pulse = 0; pulse < scatter.size(); ++pulse) {
        const Millis device = static_cast<Millis>(pulse) * 10 * kMillisPerMinute;
        broken.push_back(SyncSample{device + scatter[pulse], device});
    }
    clocks.insert_or_assign(3, ClockModel::fit(broken));

    IngestPipeline pipeline(course, clocks, entrants, 1, 16);
    const std::vector<MatId> untrusted = pipeline.untrusted_mats();
    ASSERT_EQ(untrusted.size(), 1U);
    EXPECT_EQ(untrusted[0], 3);
}

}  // namespace
}  // namespace rt
