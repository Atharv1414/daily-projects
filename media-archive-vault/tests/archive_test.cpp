/// The archive end to end: storing programmes, reading them through failures,
/// scrubbing bit rot, evacuating a dead disk, and the manifest that ties it
/// together.

#include "vault/archive.hpp"

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "vault/media.hpp"

namespace {

class ArchiveTest : public ::testing::Test {
  protected:
    void SetUp() override {
        root_ = std::filesystem::temp_directory_path() /
                ("vault-archive-" +
                 std::string(::testing::UnitTest::GetInstance()->current_test_info()->name()));
        std::filesystem::remove_all(root_);
    }
    void TearDown() override { std::filesystem::remove_all(root_); }

    [[nodiscard]] vault::Archive make(std::size_t k = 4, std::size_t m = 2,
                                      std::size_t shard_size = 4096, std::size_t racks = 6) {
        vault::ArchiveConfig config;
        config.k = k;
        config.m = m;
        config.shard_size = shard_size;
        config.max_shards_per_rack = 1;
        config.threads = 2;
        auto archive = vault::Archive::open(root_, vault::Topology::grid(racks, 2), config);
        EXPECT_TRUE(archive.ok()) << archive.error().describe();
        return std::move(archive).take();
    }

    [[nodiscard]] static std::vector<std::uint8_t> programme(std::size_t bytes,
                                                             std::uint64_t seed = 1) {
        return vault::synthetic_programme(vault::ProgrammeSpec{seed, bytes, 4096, 6});
    }

    std::filesystem::path root_;
};

TEST_F(ArchiveTest, StoresAndReadsBackExactly) {
    auto archive = make();
    const auto data = programme(100'000);
    auto report = archive.put("news.mxf", data);
    ASSERT_TRUE(report.ok()) << report.error().describe();
    EXPECT_EQ(report.value().logical_bytes, data.size());
    EXPECT_EQ(report.value().stripes, 7U);  // 100,000 bytes over 4 x 4096 per stripe
    EXPECT_EQ(report.value().shards, 42U);
    EXPECT_NEAR(report.value().overhead(), 1.72, 0.05);  // 1.5x plus tail padding

    auto fetched = archive.get("news.mxf");
    ASSERT_TRUE(fetched.ok()) << fetched.error().describe();
    EXPECT_EQ(fetched.value(), data);
    EXPECT_EQ(archive.last_read_reconstructions(), 0U);
}

TEST_F(ArchiveTest, RefusesToOverwriteAnObject) {
    auto archive = make();
    ASSERT_TRUE(archive.put("news.mxf", programme(8192)).ok());
    const auto again = archive.put("news.mxf", programme(8192, 2));
    ASSERT_FALSE(again.ok());
    EXPECT_EQ(again.error().code, vault::ErrorCode::kInvalidArgument);
}

TEST_F(ArchiveTest, RejectsDangerousAndEmptyNames) {
    auto archive = make();
    const auto data = programme(4096);
    EXPECT_FALSE(archive.put("../escape.mxf", data).ok());
    EXPECT_FALSE(archive.put("sub/dir.mxf", data).ok());
    EXPECT_FALSE(archive.put(".hidden", data).ok());
    EXPECT_FALSE(archive.put("", data).ok());
    EXPECT_FALSE(archive.put("empty.mxf", {}).ok());
    EXPECT_EQ(archive.objects().size(), 0U);
}

TEST_F(ArchiveTest, SurvivesTheLossOfExactlyMDisks) {
    auto archive = make(4, 2);
    const auto data = programme(60'000);
    ASSERT_TRUE(archive.put("news.mxf", data).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());

    archive.store().take_offline(manifest.value().devices[0][0]);
    archive.store().take_offline(manifest.value().devices[0][5]);
    auto fetched = archive.get("news.mxf");
    ASSERT_TRUE(fetched.ok()) << fetched.error().describe();
    EXPECT_EQ(fetched.value(), data);
    EXPECT_GT(archive.last_read_reconstructions(), 0U);
}

TEST_F(ArchiveTest, FailsHonestlyWhenMoreThanMDisksAreGone) {
    auto archive = make(4, 2);
    ASSERT_TRUE(archive.put("news.mxf", programme(20'000)).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());
    for (std::size_t i = 0; i < 3; ++i) {
        archive.store().take_offline(manifest.value().devices[0][i]);
    }
    const auto fetched = archive.get("news.mxf");
    ASSERT_FALSE(fetched.ok());
    EXPECT_EQ(fetched.error().code, vault::ErrorCode::kTooManyMissing);
}

TEST_F(ArchiveTest, CorruptShardsAreTreatedAsErasuresOnRead) {
    auto archive = make(4, 2);
    const auto data = programme(40'000);
    ASSERT_TRUE(archive.put("news.mxf", data).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());
    ASSERT_TRUE(archive.store()
                    .damage(manifest.value().devices[1][2], vault::ShardKey{"news.mxf", 1, 2}, 11)
                    .ok());
    auto fetched = archive.get("news.mxf");
    ASSERT_TRUE(fetched.ok());
    EXPECT_EQ(fetched.value(), data);
    EXPECT_EQ(archive.last_read_reconstructions(), 1U);
}

TEST_F(ArchiveTest, ScrubFindsAndRebuildsBitRot) {
    auto archive = make(4, 2);
    const auto data = programme(40'000);
    ASSERT_TRUE(archive.put("news.mxf", data).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());
    ASSERT_TRUE(archive.store()
                    .damage(manifest.value().devices[0][3], vault::ShardKey{"news.mxf", 0, 3}, 7)
                    .ok());

    auto report = archive.scrub("news.mxf");
    ASSERT_TRUE(report.ok()) << report.error().describe();
    EXPECT_EQ(report.value().checksum_failures, 1U);
    EXPECT_EQ(report.value().shards_repaired, 1U);
    EXPECT_FALSE(report.value().data_loss);

    // The rebuilt shard now passes on its own, so a second scrub finds nothing.
    auto again = archive.scrub("news.mxf");
    ASSERT_TRUE(again.ok());
    EXPECT_EQ(again.value().damaged(), 0U);
    EXPECT_EQ(archive.get("news.mxf").value(), data);
}

TEST_F(ArchiveTest, ScrubReportsUnreadableShardsSeparately) {
    auto archive = make(4, 2);
    ASSERT_TRUE(archive.put("news.mxf", programme(20'000)).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());
    ASSERT_TRUE(archive.store()
                    .remove(manifest.value().devices[0][1], vault::ShardKey{"news.mxf", 0, 1})
                    .ok());
    auto report = archive.scrub("news.mxf");
    ASSERT_TRUE(report.ok());
    EXPECT_EQ(report.value().unreadable, 1U);
    EXPECT_EQ(report.value().checksum_failures, 0U);
    EXPECT_EQ(report.value().shards_repaired, 1U);
}

TEST_F(ArchiveTest, ScrubRecordsDataLossWithoutPretendingToFixIt) {
    auto archive = make(4, 2);
    ASSERT_TRUE(archive.put("news.mxf", programme(8192)).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());
    for (std::size_t i = 0; i < 3; ++i) {
        ASSERT_TRUE(archive.store()
                        .remove(manifest.value().devices[0][i],
                                vault::ShardKey{"news.mxf", 0, static_cast<std::uint32_t>(i)})
                        .ok());
    }
    auto report = archive.scrub("news.mxf");
    ASSERT_TRUE(report.ok());
    EXPECT_TRUE(report.value().data_loss);
    EXPECT_EQ(report.value().shards_repaired, 0U);
    EXPECT_GE(report.value().stripes_at_risk, 1U);
}

TEST_F(ArchiveTest, ScrubCatchesAStaleShardThatStillChecksums) {
    auto archive = make(4, 2);
    const auto data = programme(8192);
    ASSERT_TRUE(archive.put("news.mxf", data).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());
    // Overwrite a parity shard with a valid-but-wrong payload: its own checksum is
    // correct, so only the parity check can find it.
    const std::vector<std::uint8_t> wrong(archive.config().shard_size, 0x5A);
    ASSERT_TRUE(archive.store()
                    .write(manifest.value().devices[0][4], vault::ShardKey{"news.mxf", 0, 4}, wrong)
                    .ok());
    auto report = archive.scrub("news.mxf");
    ASSERT_TRUE(report.ok());
    EXPECT_EQ(report.value().checksum_failures, 0U);
    EXPECT_EQ(report.value().parity_mismatches, 1U);
    EXPECT_GE(report.value().shards_repaired, 1U);
    EXPECT_EQ(archive.get("news.mxf").value(), data);
}

TEST_F(ArchiveTest, EvacuatingADeadDiskMovesItsShardsElsewhere) {
    auto archive = make(4, 2, 4096, 8);
    const auto data = programme(40'000);
    ASSERT_TRUE(archive.put("news.mxf", data).ok());
    auto before = archive.manifest("news.mxf");
    ASSERT_TRUE(before.ok());
    const std::string doomed = before.value().devices[0][0];

    auto moved = archive.evacuate_device(doomed);
    ASSERT_TRUE(moved.ok()) << moved.error().describe();
    EXPECT_GT(moved.value(), 0U);

    auto after = archive.manifest("news.mxf");
    ASSERT_TRUE(after.ok());
    for (const auto& stripe : after.value().devices) {
        for (const auto& device : stripe) {
            EXPECT_NE(device, doomed);
        }
        EXPECT_TRUE(
            vault::check_placement(archive.topology(), stripe, vault::PlacementPolicy{1}).ok());
    }
    EXPECT_EQ(archive.get("news.mxf").value(), data);
}

TEST_F(ArchiveTest, EvacuatingAnUnknownDeviceIsAnError) {
    auto archive = make();
    const auto moved = archive.evacuate_device("r99d99");
    ASSERT_FALSE(moved.ok());
    EXPECT_EQ(moved.error().code, vault::ErrorCode::kNotFound);
}

TEST_F(ArchiveTest, ObjectsAreListedInOrderAndScrubbedTogether) {
    auto archive = make();
    ASSERT_TRUE(archive.put("sport.mxf", programme(8192, 2)).ok());
    ASSERT_TRUE(archive.put("news.mxf", programme(8192, 3)).ok());
    const std::vector<std::string> expected{"news.mxf", "sport.mxf"};
    EXPECT_EQ(archive.objects(), expected);
    auto all = archive.scrub_all();
    ASSERT_TRUE(all.ok());
    EXPECT_EQ(all.value().shards_checked, 12U);
}

TEST_F(ArchiveTest, UnknownObjectsAreNotFound) {
    auto archive = make();
    EXPECT_EQ(archive.get("missing.mxf").error().code, vault::ErrorCode::kNotFound);
    EXPECT_EQ(archive.manifest("missing.mxf").error().code, vault::ErrorCode::kNotFound);
    EXPECT_FALSE(archive.scrub("missing.mxf").ok());
}

TEST_F(ArchiveTest, OpenRefusesATopologyWithTooFewFailureDomains) {
    vault::ArchiveConfig config;
    config.k = 8;
    config.m = 4;
    config.max_shards_per_rack = 1;
    const auto archive = vault::Archive::open(root_, vault::Topology::grid(5, 4), config);
    ASSERT_FALSE(archive.ok());
    EXPECT_EQ(archive.error().code, vault::ErrorCode::kPlacementImpossible);

    config.max_shards_per_rack = 3;  // 5 racks x 3 = 15 domains, enough for 12 shards
    EXPECT_TRUE(vault::Archive::open(root_, vault::Topology::grid(5, 4), config).ok());
}

TEST_F(ArchiveTest, OpenRejectsNonsenseConfiguration) {
    vault::ArchiveConfig config;
    config.shard_size = 0;
    EXPECT_FALSE(vault::Archive::open(root_, vault::Topology::grid(12, 2), config).ok());
    config.shard_size = 4096;
    config.k = 0;
    EXPECT_FALSE(vault::Archive::open(root_, vault::Topology::grid(12, 2), config).ok());
    config.k = 4;
    EXPECT_FALSE(vault::Archive::open(root_, vault::Topology{}, config).ok());
}

TEST_F(ArchiveTest, ManifestRoundTripsThroughText) {
    auto archive = make();
    ASSERT_TRUE(archive.put("news.mxf", programme(30'000)).ok());
    auto manifest = archive.manifest("news.mxf");
    ASSERT_TRUE(manifest.ok());
    auto parsed = vault::Manifest::parse(manifest.value().to_text());
    ASSERT_TRUE(parsed.ok()) << parsed.error().describe();
    EXPECT_EQ(parsed.value().object, "news.mxf");
    EXPECT_EQ(parsed.value().size, manifest.value().size);
    EXPECT_EQ(parsed.value().devices, manifest.value().devices);
    EXPECT_EQ(parsed.value().object_crc, manifest.value().object_crc);
}

TEST_F(ArchiveTest, CorruptManifestsAreRejectedNotGuessedAt) {
    EXPECT_FALSE(vault::Manifest::parse("").ok());
    EXPECT_FALSE(vault::Manifest::parse("vault-manifest 9\n").ok());
    EXPECT_FALSE(vault::Manifest::parse("vault-manifest 1\nnonsense 3\n").ok());
    EXPECT_FALSE(
        vault::Manifest::parse("vault-manifest 1\nobject a\nscheme 2 1 16\nstripes 1\n").ok());
    EXPECT_FALSE(vault::Manifest::parse("vault-manifest 1\nobject a\nscheme 2 1 16\nstripes 1\n"
                                        "shard 5 0 r1d1\n")
                     .ok());
}

TEST_F(ArchiveTest, ATornManifestIsReportedAsCorrupt) {
    auto archive = make();
    ASSERT_TRUE(archive.put("news.mxf", programme(8192)).ok());
    const auto path = root_ / "manifests" / "news.mxf.manifest";
    {
        std::ofstream out(path, std::ios::trunc);
        out << "vault-manifest 1\nobject news.mxf\nscheme 4 2 4096\nstripes 1\nshard 0 0 r1d1\n";
    }
    const auto fetched = archive.get("news.mxf");
    ASSERT_FALSE(fetched.ok());
    EXPECT_EQ(fetched.error().code, vault::ErrorCode::kCorruptManifest);
}

TEST_F(ArchiveTest, StoredBytesMatchTheCodingOverhead) {
    auto archive = make(8, 4, 4096, 12);
    const auto data = programme(8 * 4096 * 3);  // exactly three stripes
    auto report = archive.put("news.mxf", data);
    ASSERT_TRUE(report.ok());
    EXPECT_EQ(report.value().stripes, 3U);
    EXPECT_DOUBLE_EQ(report.value().overhead(), 1.5);
    // On disk there is a 32-byte header per shard on top of the coded bytes.
    EXPECT_EQ(archive.bytes_on_disk(),
              report.value().stored_bytes + report.value().shards * vault::ShardHeader::kSize);
}

TEST_F(ArchiveTest, AnObjectSurvivesLosingAWholeRack) {
    auto archive = make(8, 4, 2048, 12);
    const auto data = programme(8 * 2048 * 2);
    ASSERT_TRUE(archive.put("news.mxf", data).ok());
    // One shard per rack, so taking out four whole racks costs exactly four shards.
    for (const char* rack : {"r1", "r2", "r3", "r4"}) {
        const std::string name(rack);
        archive.store().take_offline(name + "d1");
        archive.store().take_offline(name + "d2");
    }
    auto fetched = archive.get("news.mxf");
    ASSERT_TRUE(fetched.ok()) << fetched.error().describe();
    EXPECT_EQ(fetched.value(), data);
    EXPECT_EQ(archive.last_read_reconstructions(), 8U);  // 4 shards x 2 stripes
}

}  // namespace
