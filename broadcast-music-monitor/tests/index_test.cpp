#include "bmm/index.hpp"

#include <gtest/gtest.h>

#include <filesystem>
#include <map>
#include <set>

#include "bmm/rng.hpp"
#include "test_util.hpp"

namespace bmm {
namespace {

TEST(Posting, PacksTrackAndFrame) {
    const Posting p(Posting::kMaxTracks - 1, Posting::kMaxFrames - 1);
    EXPECT_EQ(p.track(), Posting::kMaxTracks - 1);
    EXPECT_EQ(p.frame(), Posting::kMaxFrames - 1);
}

TEST(Index, FindReturnsExactlyWhatAMapWould) {
    Rng rng(5);
    std::vector<std::vector<Landmark>> marks(3);
    std::map<std::uint32_t, std::set<std::uint32_t>> expected;
    for (std::uint32_t t = 0; t < 3; ++t) {
        for (int i = 0; i < 3000; ++i) {
            // A small range of values, so that many landmarks share a hash or a bucket.
            const Landmark m{static_cast<std::uint32_t>(rng.index(1000)),
                             static_cast<float>(rng.index(6)), static_cast<float>(rng.index(12)),
                             static_cast<std::uint16_t>(1 + rng.index(63))};
            marks[t].push_back(m);
            expected[landmark_hash(m)].insert(Posting(t, m.frame).packed());
        }
    }
    const std::vector<TrackInfo> tracks(3, TrackInfo{"X", "t", "a", 1000});
    const auto index = FingerprintIndex::build_from_landmarks(tracks, marks);
    ASSERT_TRUE(index) << index.error();
    for (std::uint32_t hash = 0; hash < 1U << 19U; ++hash) {
        std::set<std::uint32_t> found;
        for (const Posting p : index.value().find(hash)) found.insert(p.packed());
        const auto it = expected.find(hash);
        ASSERT_EQ(found, it == expected.end() ? std::set<std::uint32_t>{} : it->second) << hash;
    }
    EXPECT_TRUE(index.value().find(kNoHash).empty());
}

TEST(Index, RefusesWhatItCannotStore) {
    const std::vector<std::vector<Landmark>> one(1);
    EXPECT_FALSE(FingerprintIndex::build_from_landmarks({}, one));
    EXPECT_FALSE(FingerprintIndex::build_from_landmarks(
        {TrackInfo{"LONG", "", "", Posting::kMaxFrames + 1}}, one));
}

TEST(Index, IsTheSameForAnyNumberOfThreads) {
    const auto& lib = test::Library::get();
    std::vector<TrackInfo> infos;
    for (const auto& s : lib.specs) infos.push_back(s.info);
    const auto single =
        FingerprintIndex::build(infos, [&lib](std::size_t i) { return lib.audio[i]; }, 1);
    EXPECT_EQ(single.value().serialise(), lib.index.serialise());
}

TEST(Index, SavesAndLoads) {
    const auto& index = test::Library::get().index;
    const auto path = std::filesystem::temp_directory_path() / "bmm_index_test.idx";
    const auto size = index.save(path);
    ASSERT_TRUE(size) << size.error();
    EXPECT_FALSE(std::filesystem::exists(path.string() + ".tmp"));
    const auto loaded = FingerprintIndex::load(path);
    std::filesystem::remove(path);
    ASSERT_TRUE(loaded) << loaded.error();
    EXPECT_EQ(loaded.value().tracks(), index.tracks());
    EXPECT_EQ(loaded.value().serialise(), index.serialise());
}

TEST(Index, DetectsDamage) {
    const auto bytes = test::Library::get().index.serialise();
    for (const std::size_t at : {std::size_t{20}, bytes.size() / 2, bytes.size() - 1}) {
        auto damaged = bytes;
        damaged[at] ^= 0x10U;
        EXPECT_FALSE(FingerprintIndex::deserialise(damaged)) << "byte " << at;
    }
    for (const std::size_t size : {std::size_t{0}, std::size_t{10}, bytes.size() - 1}) {
        EXPECT_FALSE(FingerprintIndex::deserialise(std::span(bytes).first(size)));
    }
    auto future = bytes;
    future[8] = 9;
    EXPECT_NE(FingerprintIndex::deserialise(future).error().find("version 9"), std::string::npos);
}

TEST(Index, LoadReportsTheFile) {
    const auto missing = FingerprintIndex::load("/nowhere/x.idx");
    ASSERT_FALSE(missing);
    EXPECT_NE(missing.error().find("/nowhere/x.idx"), std::string::npos);
}

}  // namespace
}  // namespace bmm
