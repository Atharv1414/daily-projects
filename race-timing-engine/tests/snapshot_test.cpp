#include "rt/snapshot.hpp"

#include <gtest/gtest.h>
#include <unistd.h>

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "fixtures.hpp"

namespace rt {
namespace {

/// A temporary file that cleans up after itself, whatever the test does.
class TempFile {
  public:
    explicit TempFile(const char* name)
        : path_(std::filesystem::temp_directory_path() /
                (std::string("rt-test-") + name + "-" + std::to_string(::getpid()))) {}
    ~TempFile() {
        std::error_code ignored;
        std::filesystem::remove(path_, ignored);
    }
    TempFile(const TempFile&) = delete;
    TempFile& operator=(const TempFile&) = delete;
    TempFile(TempFile&&) = delete;
    TempFile& operator=(TempFile&&) = delete;

    [[nodiscard]] const std::filesystem::path& path() const noexcept { return path_; }

  private:
    std::filesystem::path path_;
};

RaceArchive small_archive() {
    RaceArchive archive;
    archive.course = testing::small_course();
    archive.entrants = {testing::runner(1, 101), testing::runner(2, 102, "V40W", "")};
    for (int index = 0; index < 12; ++index) {
        TagRead read;
        read.tag = index % 2 == 0 ? 1 : 2;
        read.mat = static_cast<MatId>(1 + (index % 4));
        read.antenna = static_cast<std::uint8_t>(index % 4);
        read.rssi_dbm = static_cast<std::int16_t>(-70 + index);
        read.device_time = testing::at(index, index);
        archive.reads.push_back(read);
    }
    archive.syncs.emplace(1,
                          std::vector<SyncSample>{SyncSample{1000, 900}, SyncSample{2000, 1900}});
    archive.syncs.emplace(3, std::vector<SyncSample>{SyncSample{1000, 1100}});
    return archive;
}

TEST(Crc32, MatchesTheKnownValueForTheStandardCheckString) {
    const std::string text = "123456789";
    const auto* bytes = reinterpret_cast<const std::byte*>(text.data());
    EXPECT_EQ(crc32(std::span<const std::byte>(bytes, text.size())), 0xCBF43926U);
}

TEST(Crc32, ChangesWhenAnyByteChanges) {
    const std::string first = "marshgate";
    const std::string second = "marshgatf";
    const auto* left = reinterpret_cast<const std::byte*>(first.data());
    const auto* right = reinterpret_cast<const std::byte*>(second.data());
    EXPECT_NE(crc32(std::span<const std::byte>(left, first.size())),
              crc32(std::span<const std::byte>(right, second.size())));
}

TEST(Archive, RoundTripsEverythingItWasGiven) {
    const TempFile file("round-trip");
    const RaceArchive original = small_archive();
    save_archive(file.path(), original);

    std::string error;
    const auto loaded = load_archive(file.path(), &error);
    ASSERT_TRUE(loaded.has_value()) << error;
    EXPECT_EQ(loaded->course.name, original.course.name);
    EXPECT_EQ(loaded->course.gun_time, original.course.gun_time);
    EXPECT_DOUBLE_EQ(loaded->course.fastest_metres_per_second,
                     original.course.fastest_metres_per_second);
    ASSERT_EQ(loaded->course.mats.size(), original.course.mats.size());
    EXPECT_EQ(loaded->course.mats[1].name, original.course.mats[1].name);
    EXPECT_DOUBLE_EQ(loaded->course.mats[1].metres, original.course.mats[1].metres);
    EXPECT_FALSE(loaded->course.mats[1].mandatory);

    ASSERT_EQ(loaded->entrants.size(), 2U);
    EXPECT_EQ(loaded->entrants[1].category, "V40W");
    EXPECT_TRUE(loaded->entrants[1].club.empty());

    ASSERT_EQ(loaded->reads.size(), original.reads.size());
    for (std::size_t index = 0; index < loaded->reads.size(); ++index) {
        EXPECT_EQ(loaded->reads[index].tag, original.reads[index].tag);
        EXPECT_EQ(loaded->reads[index].mat, original.reads[index].mat);
        EXPECT_EQ(loaded->reads[index].rssi_dbm, original.reads[index].rssi_dbm);
        EXPECT_EQ(loaded->reads[index].device_time, original.reads[index].device_time);
    }
    EXPECT_EQ(loaded->syncs.at(1).size(), 2U);
    EXPECT_EQ(loaded->syncs.at(3)[0].device_time, 1100);
}

TEST(Archive, OverwritingReplacesTheWholeFile) {
    const TempFile file("overwrite");
    save_archive(file.path(), small_archive());
    RaceArchive smaller = small_archive();
    smaller.reads.clear();
    save_archive(file.path(), smaller);

    const auto loaded = load_archive(file.path());
    ASSERT_TRUE(loaded.has_value());
    EXPECT_TRUE(loaded->reads.empty());
    EXPECT_FALSE(std::filesystem::exists(file.path().string() + ".part"));
}

TEST(Archive, RefusesAFileThatIsNotThere) {
    std::string error;
    EXPECT_FALSE(load_archive("/nowhere/at/all/marshgate.rtarc", &error).has_value());
    EXPECT_FALSE(error.empty());
}

TEST(Archive, RefusesSomethingThatIsNotAnArchive) {
    const TempFile file("not-an-archive");
    {
        std::ofstream out(file.path(), std::ios::binary);
        out << "these are not the bytes you are looking for";
    }
    std::string error;
    EXPECT_FALSE(load_archive(file.path(), &error).has_value());
    EXPECT_EQ(error, "not a race archive");
}

TEST(Archive, RefusesATruncatedFile) {
    const TempFile file("truncated");
    save_archive(file.path(), small_archive());
    const auto size = std::filesystem::file_size(file.path());
    std::filesystem::resize_file(file.path(), size / 2);

    std::string error;
    EXPECT_FALSE(load_archive(file.path(), &error).has_value());
    EXPECT_FALSE(error.empty());
}

TEST(Archive, RefusesAFileWithOneByteChanged) {
    const TempFile file("damaged");
    save_archive(file.path(), small_archive());
    {
        std::fstream out(file.path(), std::ios::binary | std::ios::in | std::ios::out);
        out.seekp(40);
        const char byte = 0x5A;
        out.write(&byte, 1);
    }
    std::string error;
    EXPECT_FALSE(load_archive(file.path(), &error).has_value());
    EXPECT_NE(error.find("checksum"), std::string::npos);
}

TEST(Archive, RefusesAnEmptyFile) {
    const TempFile file("empty");
    {
        const std::ofstream out(file.path(), std::ios::binary);
    }
    std::string error;
    EXPECT_FALSE(load_archive(file.path(), &error).has_value());
    EXPECT_NE(error.find("too short"), std::string::npos);
}

TEST(Archive, HandlesAnEmptyFieldWithoutComplaint) {
    const TempFile file("no-entrants");
    RaceArchive archive;
    archive.course = testing::small_course();
    save_archive(file.path(), archive);
    const auto loaded = load_archive(file.path());
    ASSERT_TRUE(loaded.has_value());
    EXPECT_TRUE(loaded->entrants.empty());
    EXPECT_TRUE(loaded->reads.empty());
}

}  // namespace
}  // namespace rt
