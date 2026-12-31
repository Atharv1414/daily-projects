/// Shard persistence: checksums, atomic replacement, offline devices.

#include "vault/shard_store.hpp"

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <numeric>
#include <string>
#include <vector>

namespace {

class ShardStoreTest : public ::testing::Test {
  protected:
    void SetUp() override {
        root_ =
            std::filesystem::temp_directory_path() /
            ("vault-store-" + std::to_string(::testing::UnitTest::GetInstance()->random_seed()) +
             "-" + ::testing::UnitTest::GetInstance()->current_test_info()->name());
        std::filesystem::remove_all(root_);
    }
    void TearDown() override { std::filesystem::remove_all(root_); }

    [[nodiscard]] std::vector<std::uint8_t> payload(std::size_t size = 256) const {
        std::vector<std::uint8_t> bytes(size);
        std::iota(bytes.begin(), bytes.end(), std::uint8_t{3});
        return bytes;
    }

    std::filesystem::path root_;
};

TEST_F(ShardStoreTest, RoundTripsAShard) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 2, 7};
    const auto bytes = payload();
    ASSERT_TRUE(store.write("r1d1", key, bytes).ok());
    EXPECT_TRUE(store.exists("r1d1", key));
    auto read = store.read("r1d1", key);
    ASSERT_TRUE(read.ok()) << read.error().describe();
    EXPECT_EQ(read.value(), bytes);
}

TEST_F(ShardStoreTest, ShardFileCarriesAThirtyTwoByteHeader) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 0, 0};
    ASSERT_TRUE(store.write("r1d1", key, payload(100)).ok());
    const auto path = root_ / "r1d1" / "news.mxf" / "0-0.shard";
    EXPECT_EQ(std::filesystem::file_size(path), 100U + vault::ShardHeader::kSize);
}

TEST_F(ShardStoreTest, MissingShardIsNotFound) {
    vault::ShardStore store(root_);
    const auto read = store.read("r1d1", vault::ShardKey{"nothing.mxf", 0, 0});
    ASSERT_FALSE(read.ok());
    EXPECT_EQ(read.error().code, vault::ErrorCode::kNotFound);
}

TEST_F(ShardStoreTest, CorruptPayloadFailsItsChecksum) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 1, 3};
    ASSERT_TRUE(store.write("r2d1", key, payload()).ok());
    ASSERT_TRUE(store.damage("r2d1", key, 64).ok());
    const auto read = store.read("r2d1", key);
    ASSERT_FALSE(read.ok());
    EXPECT_EQ(read.error().code, vault::ErrorCode::kChecksumMismatch);
}

TEST_F(ShardStoreTest, CorruptHeaderIsCaughtToo) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 1, 3};
    ASSERT_TRUE(store.write("r2d1", key, payload()).ok());
    const auto path = root_ / "r2d1" / "news.mxf" / "1-3.shard";
    {
        std::fstream file(path, std::ios::binary | std::ios::in | std::ios::out);
        file.seekp(12);  // the length field
        const char byte = 0x7F;
        file.write(&byte, 1);
    }
    const auto read = store.read("r2d1", key);
    ASSERT_FALSE(read.ok());
    EXPECT_EQ(read.error().code, vault::ErrorCode::kChecksumMismatch);
}

TEST_F(ShardStoreTest, TruncatedFileIsRejected) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 0, 1};
    ASSERT_TRUE(store.write("r2d2", key, payload()).ok());
    const auto path = root_ / "r2d2" / "news.mxf" / "0-1.shard";
    std::filesystem::resize_file(path, 40);
    const auto read = store.read("r2d2", key);
    ASSERT_FALSE(read.ok());
    EXPECT_EQ(read.error().code, vault::ErrorCode::kChecksumMismatch);
}

TEST_F(ShardStoreTest, AMisfiledShardIsRefused) {
    vault::ShardStore store(root_);
    ASSERT_TRUE(store.write("r1d1", vault::ShardKey{"news.mxf", 0, 1}, payload()).ok());
    // Move the file so it looks like a different object's shard.
    std::filesystem::create_directories(root_ / "r1d1" / "sport.mxf");
    std::filesystem::rename(root_ / "r1d1" / "news.mxf" / "0-1.shard",
                            root_ / "r1d1" / "sport.mxf" / "0-1.shard");
    const auto read = store.read("r1d1", vault::ShardKey{"sport.mxf", 0, 1});
    ASSERT_FALSE(read.ok());
    EXPECT_EQ(read.error().code, vault::ErrorCode::kChecksumMismatch);
}

TEST_F(ShardStoreTest, OfflineDevicesRefuseReadsAndWrites) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 0, 0};
    ASSERT_TRUE(store.write("r3d1", key, payload()).ok());
    store.take_offline("r3d1");
    EXPECT_FALSE(store.online("r3d1"));
    EXPECT_EQ(store.read("r3d1", key).error().code, vault::ErrorCode::kIoFailure);
    EXPECT_EQ(store.write("r3d1", key, payload()).error().code, vault::ErrorCode::kIoFailure);
    store.bring_online("r3d1");
    EXPECT_TRUE(store.read("r3d1", key).ok());
}

TEST_F(ShardStoreTest, RewriteReplacesTheShardWhole) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 0, 0};
    ASSERT_TRUE(store.write("r1d1", key, payload(128)).ok());
    ASSERT_TRUE(store.write("r1d1", key, payload(64)).ok());
    auto read = store.read("r1d1", key);
    ASSERT_TRUE(read.ok());
    EXPECT_EQ(read.value().size(), 64U);
    // No temporary file is left behind by the rename.
    EXPECT_FALSE(std::filesystem::exists(root_ / "r1d1" / "news.mxf" / "0-0.shard.tmp"));
}

TEST_F(ShardStoreTest, RemoveDeletesAndReportsMissing) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 4, 4};
    ASSERT_TRUE(store.write("r1d1", key, payload()).ok());
    EXPECT_TRUE(store.remove("r1d1", key).ok());
    EXPECT_FALSE(store.exists("r1d1", key));
    EXPECT_EQ(store.remove("r1d1", key).error().code, vault::ErrorCode::kNotFound);
}

TEST_F(ShardStoreTest, DamageBeyondTheEndIsRefused) {
    vault::ShardStore store(root_);
    const vault::ShardKey key{"news.mxf", 0, 0};
    ASSERT_TRUE(store.write("r1d1", key, payload(16)).ok());
    EXPECT_FALSE(store.damage("r1d1", key, 1000).ok());
    EXPECT_FALSE(store.damage("r1d1", vault::ShardKey{"absent.mxf", 0, 0}, 0).ok());
}

TEST_F(ShardStoreTest, BytesOnDiskCountsHeadersAsWell) {
    vault::ShardStore store(root_);
    ASSERT_TRUE(store.write("r1d1", vault::ShardKey{"a.mxf", 0, 0}, payload(100)).ok());
    ASSERT_TRUE(store.write("r2d1", vault::ShardKey{"a.mxf", 0, 1}, payload(100)).ok());
    EXPECT_EQ(store.bytes_on_disk(), 2 * (100 + vault::ShardHeader::kSize));
}

TEST_F(ShardStoreTest, KeysOrderByObjectThenStripeThenIndex) {
    const vault::ShardKey a{"a.mxf", 0, 1};
    const vault::ShardKey b{"a.mxf", 1, 0};
    const vault::ShardKey c{"b.mxf", 0, 0};
    EXPECT_TRUE(a < b);
    EXPECT_TRUE(b < c);
    EXPECT_EQ(a.filename(), "0-1.shard");
}

}  // namespace
