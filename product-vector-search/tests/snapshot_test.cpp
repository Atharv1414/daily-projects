#include "pvs/snapshot.hpp"

#include <gtest/gtest.h>
#include <unistd.h>

#include <cstring>
#include <fstream>
#include <iterator>

#include "fixtures.hpp"

namespace pvs {
namespace {

class Snapshot : public ::testing::Test {
  protected:
    void SetUp() override {
        const std::string name = ::testing::UnitTest::GetInstance()->current_test_info()->name();
        folder_ = std::filesystem::temp_directory_path() /
                  ("pvs-" + name + "-" + std::to_string(::getpid()));
        std::filesystem::create_directories(folder_);
        path_ = folder_ / "index.pvs";
    }
    void TearDown() override { std::filesystem::remove_all(folder_); }

    [[nodiscard]] std::vector<char> bytes() const {
        std::ifstream in(path_, std::ios::binary);
        return {std::istreambuf_iterator<char>(in), {}};
    }
    void replace(const std::vector<char>& content) const {
        std::ofstream out(path_, std::ios::binary | std::ios::trunc);
        out.write(content.data(), static_cast<std::streamsize>(content.size()));
    }

    std::filesystem::path folder_;
    std::filesystem::path path_;
};

SearchEngine sample(bool quantised) {
    SearchEngine engine(test::small_config(12, quantised));
    engine.bulk_load(test::random_products(300, 12, 41), 1);
    engine.remove(7);
    engine.compact();   // one free slot
    engine.remove(20);  // one tombstone
    return engine;
}

TEST(Crc32, MatchesThePublishedCheckValue) {
    const std::string_view text = "123456789";
    EXPECT_EQ(crc32(std::as_bytes(std::span(text.data(), text.size()))), 0xCBF43926U);
}

TEST_F(Snapshot, RoundTripGivesIdenticalAnswers) {
    for (const bool quantised : {false, true}) {
        const auto engine = sample(quantised);
        engine.save(path_);
        const auto copy = SearchEngine::load(path_);
        EXPECT_EQ(copy.stats().live, 298U);
        EXPECT_EQ(copy.stats().tombstones, 1U);
        EXPECT_EQ(copy.stats().free_slots, 1U);
        EXPECT_EQ(copy.find(33), engine.find(33));
        Rng rng(1);
        for (int i = 0; i < 20; ++i) {
            const auto query = test::random_vector(12, rng);
            const SearchRequest request{query, 10, 40, {}, Strategy::Navigate};
            EXPECT_EQ(copy.search(request).hits, engine.search(request).hits);
        }
    }
    EXPECT_FALSE(std::filesystem::exists(folder_ / "index.pvs.tmp"));
}

TEST_F(Snapshot, LoadedEngineAcceptsWrites) {
    sample(true).save(path_);
    auto engine = SearchEngine::load(path_);
    Rng rng(2);
    const auto fresh = test::random_vector(12, rng);
    engine.upsert({900, {}, fresh});
    EXPECT_EQ(engine.stats().free_slots, 0U);
    EXPECT_EQ(engine.search({fresh, 1, 40, {}, Strategy::Navigate}).hits.front().id, 900U);
}

TEST_F(Snapshot, EmptyEngineRoundTrips) {
    SearchEngine(test::small_config(12, true)).save(path_);
    auto engine = SearchEngine::load(path_);
    EXPECT_EQ(engine.stats().live, 0U);
    engine.bulk_load(test::random_products(30, 12, 1), 1);
    EXPECT_EQ(engine.stats().live, 30U);
}

TEST_F(Snapshot, AnyFlippedByteIsCaught) {
    sample(false).save(path_);
    const auto good = bytes();
    for (std::size_t at = 0; at < good.size(); at += good.size() / 60) {
        auto bad = good;
        bad[at] = static_cast<char>(bad[at] ^ 0x10);
        replace(bad);
        EXPECT_THROW(static_cast<void>(SearchEngine::load(path_)), SnapshotError) << "byte " << at;
    }
}

TEST_F(Snapshot, TruncatedAndPaddedFilesAreCaught) {
    sample(false).save(path_);
    const auto good = bytes();
    for (const std::size_t keep :
         {std::size_t{0}, std::size_t{5}, std::size_t{12}, good.size() / 2, good.size() - 1}) {
        replace({good.begin(), good.begin() + static_cast<std::ptrdiff_t>(keep)});
        EXPECT_THROW(static_cast<void>(SearchEngine::load(path_)), SnapshotError) << keep;
    }
    auto padded = good;
    padded.push_back('x');
    replace(padded);
    EXPECT_THROW(static_cast<void>(SearchEngine::load(path_)), SnapshotError);
}

TEST_F(Snapshot, ValidChecksumDoesNotExcuseABadHeader) {
    // Rewrite the dimension and fix the checksum, as a buggy writer might.
    sample(false).save(path_);
    auto bad = bytes();
    std::uint64_t length = 0;
    std::memcpy(&length, bad.data() + 8, sizeof(length));
    const std::uint64_t dim = 13;
    std::memcpy(bad.data() + 20, &dim, sizeof(dim));
    const auto crc = crc32(std::as_bytes(std::span(bad)).subspan(20, length));
    std::memcpy(bad.data() + 16, &crc, sizeof(crc));
    replace(bad);
    EXPECT_THROW(static_cast<void>(SearchEngine::load(path_)), SnapshotError);
}

TEST_F(Snapshot, MissingFileAndUnwritableFolder) {
    EXPECT_THROW(static_cast<void>(SearchEngine::load(folder_ / "nothing.pvs")), SnapshotError);
    EXPECT_THROW(sample(false).save(folder_ / "no" / "such" / "folder.pvs"), SnapshotError);
}

}  // namespace
}  // namespace pvs
