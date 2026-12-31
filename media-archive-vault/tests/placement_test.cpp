/// Failure-domain placement.

#include "vault/placement.hpp"

#include <gtest/gtest.h>

#include <map>
#include <set>
#include <string>
#include <vector>

namespace {

TEST(Topology, GridNamesRacksAndDevices) {
    const auto topology = vault::Topology::grid(3, 2);
    EXPECT_EQ(topology.size(), 6U);
    const std::vector<std::string> racks{"r1", "r2", "r3"};
    EXPECT_EQ(topology.racks(), racks);
    EXPECT_EQ(topology.rack_of("r2d2").value(), "r2");
    EXPECT_FALSE(topology.rack_of("nope").ok());
}

TEST(Placement, SpreadsOneShardPerRack) {
    const auto topology = vault::Topology::grid(12, 2);
    std::map<std::string, std::size_t> load;
    const auto placement = vault::plan_placement(topology, 12, vault::PlacementPolicy{1}, load);
    ASSERT_TRUE(placement.ok()) << placement.error().describe();
    EXPECT_EQ(placement.value().device_for_shard.size(), 12U);
    for (const auto& [rack, count] : placement.value().shards_per_rack) {
        EXPECT_EQ(count, 1U) << "rack " << rack;
    }
}

TEST(Placement, NeverPutsTwoShardsOnOneDisk) {
    const auto topology = vault::Topology::grid(4, 3);
    std::map<std::string, std::size_t> load;
    const auto placement = vault::plan_placement(topology, 8, vault::PlacementPolicy{2}, load);
    ASSERT_TRUE(placement.ok());
    const std::set<std::string> unique(placement.value().device_for_shard.begin(),
                                       placement.value().device_for_shard.end());
    EXPECT_EQ(unique.size(), 8U);
}

TEST(Placement, RespectsTheRackCap) {
    const auto topology = vault::Topology::grid(4, 4);
    std::map<std::string, std::size_t> load;
    const auto placement = vault::plan_placement(topology, 12, vault::PlacementPolicy{3}, load);
    ASSERT_TRUE(placement.ok());
    for (const auto& [rack, count] : placement.value().shards_per_rack) {
        EXPECT_LE(count, 3U) << "rack " << rack;
    }
    EXPECT_TRUE(vault::check_placement(topology, placement.value().device_for_shard,
                                       vault::PlacementPolicy{3})
                    .ok());
}

TEST(Placement, FailsWhenTheTopologyIsTooSmall) {
    const auto topology = vault::Topology::grid(3, 2);
    std::map<std::string, std::size_t> load;
    const auto placement = vault::plan_placement(topology, 12, vault::PlacementPolicy{1}, load);
    ASSERT_FALSE(placement.ok());
    EXPECT_EQ(placement.error().code, vault::ErrorCode::kPlacementImpossible);
}

TEST(Placement, SpreadsSuccessiveObjectsAcrossDisks) {
    const auto topology = vault::Topology::grid(6, 2);
    std::map<std::string, std::size_t> load;
    for (int object = 0; object < 6; ++object) {
        ASSERT_TRUE(vault::plan_placement(topology, 6, vault::PlacementPolicy{1}, load).ok());
    }
    // 36 shards over 12 disks: every disk should carry some, none more than four.
    EXPECT_EQ(load.size(), 12U);
    for (const auto& [device, count] : load) {
        EXPECT_GE(count, 1U) << device;
        EXPECT_LE(count, 4U) << device;
    }
}

TEST(Placement, AvoidsDevicesTheCallerRulesOut) {
    const auto topology = vault::Topology::grid(13, 1);
    std::map<std::string, std::size_t> load;
    const std::vector<std::string> avoid{"r1d1", "r5d1"};
    const auto placement =
        vault::plan_placement(topology, 11, vault::PlacementPolicy{1}, load, avoid);
    ASSERT_TRUE(placement.ok());
    for (const auto& device : placement.value().device_for_shard) {
        EXPECT_NE(device, "r1d1");
        EXPECT_NE(device, "r5d1");
    }
}

TEST(Placement, RejectsNonsenseArguments) {
    const auto topology = vault::Topology::grid(2, 2);
    std::map<std::string, std::size_t> load;
    EXPECT_FALSE(vault::plan_placement(topology, 0, vault::PlacementPolicy{1}, load).ok());
    EXPECT_FALSE(vault::plan_placement(topology, 2, vault::PlacementPolicy{0}, load).ok());
}

TEST(Placement, CheckCatchesADoubledDiskAndAFullRack) {
    const auto topology = vault::Topology::grid(3, 2);
    const std::vector<std::string> doubled{"r1d1", "r1d1", "r2d1"};
    const auto twice = vault::check_placement(topology, doubled, vault::PlacementPolicy{2});
    ASSERT_FALSE(twice.ok());
    EXPECT_EQ(twice.error().code, vault::ErrorCode::kPlacementImpossible);

    const std::vector<std::string> crowded{"r1d1", "r1d2", "r2d1"};
    EXPECT_FALSE(vault::check_placement(topology, crowded, vault::PlacementPolicy{1}).ok());
    EXPECT_TRUE(vault::check_placement(topology, crowded, vault::PlacementPolicy{2}).ok());
}

TEST(Placement, CheckRejectsAnUnknownDevice) {
    const auto topology = vault::Topology::grid(2, 1);
    const std::vector<std::string> ghost{"r1d1", "r9d9"};
    const auto status = vault::check_placement(topology, ghost, vault::PlacementPolicy{1});
    ASSERT_FALSE(status.ok());
    EXPECT_EQ(status.error().code, vault::ErrorCode::kNotFound);
}

}  // namespace
