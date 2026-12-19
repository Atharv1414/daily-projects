#include "tlp/packer.hpp"

#include <gtest/gtest.h>

#include <algorithm>

#include "test_helpers.hpp"
#include "tlp/io.hpp"

using namespace tlp;
using tlp::test::make_item;
using tlp::test::uk_pallets;

namespace {

PackOptions quick(std::size_t restarts = 6) {
    PackOptions o;
    o.restarts = restarts;
    o.threads = 2;
    return o;
}

void expect_valid(const std::vector<Item>& items, const TrailerSpec& t, const Plan& p,
                  const PackOptions& o) {
    const auto v = validate(items, t, p, o.min_support);
    for (const auto& x : v) {
        ADD_FAILURE() << to_string(x.kind) << ": " << x.detail;
    }
}

}  // namespace

TEST(Packer, TwentySixUkPalletsFillTheFloorExactly) {
    const auto t = curtainsider();
    auto items = uk_pallets(27, 1500, 500.0, 0.0);
    const auto o = quick();
    const Plan p = plan_load(items, t, o);
    EXPECT_EQ(p.placements.size(), 26U);  // 13 rows of two, pallets turned 1,000 mm deep
    ASSERT_EQ(p.unplaced.size(), 1U);
    EXPECT_NE(p.unplaced[0].reason.find("no feasible"), std::string::npos);
    expect_valid(items, t, p, o);
}

TEST(Packer, LowPalletsAreDoubleStacked) {
    const auto t = curtainsider();
    auto items = uk_pallets(40, 1200, 300.0, 1000.0);
    const auto o = quick();
    const Plan p = plan_load(items, t, o);
    EXPECT_EQ(p.placements.size(), 40U);
    const auto stacked = std::count_if(p.placements.begin(), p.placements.end(),
                                       [](const Placement& x) { return x.box.min.z > 0; });
    EXPECT_GE(stacked, 14);
    expect_valid(items, t, p, o);
}

TEST(Packer, NothingIsStackedOnFragileItems) {
    const auto t = curtainsider();
    std::vector<Item> items;
    for (int i = 0; i < 30; ++i) {
        items.push_back(
            make_item("F" + std::to_string(i), {1200, 1000, 1000}, 100.0, 2000.0, 1, true, true));
    }
    const Plan p = plan_load(items, t, quick());
    EXPECT_EQ(p.placements.size(), 26U);
    for (const auto& x : p.placements) {
        EXPECT_EQ(x.box.min.z, 0);
    }
}

TEST(Packer, TopLoadRatingLimitsStacking) {
    const auto t = curtainsider();
    std::vector<Item> items;
    items.push_back(make_item("BASE", {1200, 1000, 1000}, 400.0, 300.0));
    items.push_back(make_item("HEAVY", {1200, 1000, 1000}, 350.0, 0.0));
    items.push_back(make_item("LIGHT", {1200, 1000, 1000}, 250.0, 0.0));
    const Plan p = plan_load(items, t, quick(3));
    for (const auto& x : p.placements) {
        if (items[x.item].id == "HEAVY") {
            EXPECT_EQ(x.box.min.z, 0);  // too heavy for BASE's 300 kg rating
        }
    }
    EXPECT_TRUE(validate(items, t, p, 0.75).empty());
}

TEST(Packer, UprightItemsStayUpright) {
    const auto t = curtainsider();
    std::vector<Item> items;
    for (int i = 0; i < 10; ++i) {
        items.push_back(make_item("C" + std::to_string(i), {800, 720, 1750}, 200.0, 0.0));
    }
    const Plan p = plan_load(items, t, quick());
    for (const auto& x : p.placements) {
        EXPECT_EQ(x.box.size.height, 1750);
    }
}

TEST(Packer, LooseCartonsMayRotateToFit) {
    TrailerSpec t = curtainsider();
    t.internal = {700, 2480, 450};  // a shallow slot: only fits lying down
    std::vector<Item> items{make_item("CTN", {400, 600, 600}, 10.0, 0.0, 1, false)};
    const Plan p = plan_load(items, t, quick(1));
    ASSERT_EQ(p.placements.size(), 1U);
    EXPECT_LE(p.placements[0].box.size.height, 450);
}

TEST(Packer, OversizeItemIsRejectedWithReason) {
    const auto t = curtainsider();
    std::vector<Item> items{make_item("BEAM", {14000, 300, 300}, 400.0, 0.0)};
    const Plan p = plan_load(items, t, quick(1));
    ASSERT_EQ(p.unplaced.size(), 1U);
    EXPECT_NE(p.unplaced[0].reason.find("larger than the trailer"), std::string::npos);
}

TEST(Packer, PayloadIsNeverExceeded) {
    const auto t = curtainsider();
    auto items = uk_pallets(26, 1200, 1250.0, 0.0);  // 32.5 t on offer, 29 t allowed
    const Plan p = plan_load(items, t, quick());
    EXPECT_LE(p.placed_weight_kg, t.max_payload_kg);
    EXPECT_EQ(p.placements.size(), 23U);
    EXPECT_NE(p.unplaced.front().reason.find("payload"), std::string::npos);
}

TEST(Packer, EarlierDropsEndUpNearerTheDoors) {
    const auto t = curtainsider();
    std::vector<Item> items;
    for (int drop = 1; drop <= 3; ++drop) {
        for (int i = 0; i < 6; ++i) {
            items.push_back(make_item("D" + std::to_string(drop) + "-" + std::to_string(i),
                                      {1200, 1000, 1400}, 400.0, 0.0, drop));
        }
    }
    const auto o = quick();
    const Plan p = plan_load(items, t, o);
    ASSERT_EQ(p.placements.size(), 18U);
    Mm min_drop1 = t.internal.length;
    Mm max_drop3 = 0;
    for (const auto& x : p.placements) {
        if (items[x.item].drop == 1) {
            min_drop1 = std::min(min_drop1, x.box.min.x);
        }
        if (items[x.item].drop == 3) {
            max_drop3 = std::max(max_drop3, x.box.x1());
        }
    }
    EXPECT_LE(max_drop3, min_drop1);
    expect_valid(items, t, p, o);
}

TEST(Packer, LaterDropIsNotStackedOnEarlierDrop) {
    const auto t = curtainsider();
    std::vector<Item> items{make_item("EARLY", {1200, 1000, 1000}, 300.0, 1000.0, 1),
                            make_item("LATE", {1200, 1000, 1000}, 300.0, 1000.0, 2)};
    // Force the earlier drop first so the later one would want to sit on it.
    const std::vector<std::size_t> order{0, 1};
    const Plan p = pack_once(items, t, order, PlacementRule::kNoseThenFloor, quick(1));
    ASSERT_EQ(p.placements.size(), 2U);
    EXPECT_EQ(p.placements[1].box.min.z, 0);
}

TEST(Packer, SameSeedSameAnswerOnAnyThreadCount) {
    const auto t = curtainsider();
    GeneratorOptions g;
    g.seed = 3;
    g.drops = 4;
    const auto items = expand(generate_manifest(t, g));
    PackOptions one = quick(24);
    one.threads = 1;
    PackOptions many = quick(24);
    many.threads = 8;
    const Plan a = plan_load(items, t, one);
    const Plan b = plan_load(items, t, many);
    EXPECT_EQ(a.restart, b.restart);
    ASSERT_EQ(a.placements.size(), b.placements.size());
    for (std::size_t i = 0; i < a.placements.size(); ++i) {
        EXPECT_EQ(a.placements[i].box, b.placements[i].box);
    }
}

TEST(Packer, MoreRestartsNeverMakeThePlanWorse) {
    const auto t = curtainsider();
    GeneratorOptions g;
    g.seed = 12;
    g.drops = 5;
    g.fill = 1.05;
    const auto items = expand(generate_manifest(t, g));
    const Plan single = plan_load(items, t, quick(1));
    const Plan searched = plan_load(items, t, quick(32));
    EXPECT_FALSE(better(single, searched));
}

TEST(Packer, BalancingShiftKeepsAxlesLegal) {
    const auto t = curtainsider();
    auto items = uk_pallets(12, 1500, 1900.0, 0.0);  // 22.8 t on half the deck
    PackOptions no_shift = quick(3);
    no_shift.optimise_shift = false;
    const Plan raw = plan_load(items, t, no_shift);
    const Plan balanced = plan_load(items, t, quick(3));
    EXPECT_FALSE(raw.axles_ok);
    EXPECT_TRUE(balanced.axles_ok);
    EXPECT_GT(balanced.shift, 0);
    EXPECT_TRUE(validate(items, t, balanced, 0.75).empty());
}

TEST(Packer, GeneratedManifestsPackWithoutViolations) {
    const auto t = curtainsider();
    for (std::uint64_t seed = 1; seed <= 6; ++seed) {
        GeneratorOptions g;
        g.seed = seed;
        g.drops = 3 + static_cast<int>(seed % 3);
        const auto items = expand(generate_manifest(t, g));
        const auto o = quick(8);
        const Plan p = plan_load(items, t, o);
        EXPECT_GT(p.volume_utilisation, 0.3) << "seed " << seed;
        expect_valid(items, t, p, o);
    }
}

TEST(Packer, EmptyManifestGivesEmptyPlan) {
    const std::vector<Item> none;
    const Plan p = plan_load(none, curtainsider(), quick(2));
    EXPECT_TRUE(p.placements.empty());
    EXPECT_TRUE(p.unplaced.empty());
    EXPECT_TRUE(p.axles_ok);
}

TEST(Packer, BaseOrderPutsFurthestDropFirst) {
    std::vector<Item> items{make_item("A", {100, 100, 100}, 1, 0, 1),
                            make_item("B", {100, 100, 100}, 1, 0, 3),
                            make_item("C", {100, 100, 100}, 1, 0, 2)};
    const auto order = base_order(items);
    EXPECT_EQ(order, (std::vector<std::size_t>{1, 2, 0}));
}
