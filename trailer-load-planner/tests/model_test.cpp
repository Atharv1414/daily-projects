#include "tlp/model.hpp"

#include <gtest/gtest.h>

#include <algorithm>

#include "tlp/core.hpp"

using namespace tlp;

TEST(Geometry, TouchingFacesDoNotIntersect) {
    const Box a{{0, 0, 0}, {1000, 1000, 1000}};
    const Box b{{1000, 0, 0}, {1000, 1000, 1000}};
    EXPECT_FALSE(intersects(a, b));
    const Box c{{999, 0, 0}, {1000, 1000, 1000}};
    EXPECT_TRUE(intersects(a, c));
}

TEST(Geometry, FootprintOverlapIsAreaOfIntersection) {
    const Box a{{0, 0, 0}, {1200, 1000, 100}};
    const Box b{{600, 500, 100}, {1200, 1000, 100}};
    EXPECT_EQ(footprint_overlap(a, b), 600 * 500);
}

TEST(Geometry, DoorViewOverlapIgnoresDepth) {
    const Box a{{0, 0, 0}, {1000, 1000, 1000}};
    const Box b{{5000, 500, 0}, {1000, 1000, 1000}};
    const Box c{{5000, 1000, 0}, {1000, 1000, 1000}};
    EXPECT_TRUE(overlaps_from_doors(a, b));
    EXPECT_FALSE(overlaps_from_doors(a, c));
}

TEST(Geometry, InsideRespectsAllWalls) {
    const Dims space{13600, 2480, 2700};
    EXPECT_TRUE(inside(Box{{12600, 1480, 1700}, {1000, 1000, 1000}}, space));
    EXPECT_FALSE(inside(Box{{12601, 0, 0}, {1000, 1000, 1000}}, space));
    EXPECT_FALSE(inside(Box{{-1, 0, 0}, {1000, 1000, 1000}}, space));
}

TEST(Geometry, UprightItemsOnlyTurnAboutVertical) {
    const Dims d{1200, 1000, 1500};
    const auto up = orientations(true);
    ASSERT_EQ(up.size(), 2U);
    for (const Orientation o : up) {
        EXPECT_EQ(oriented(d, o).height, 1500);
    }
    EXPECT_EQ(orientations(false).size(), 6U);
}

TEST(Geometry, EveryOrientationKeepsVolume) {
    const Dims d{600, 400, 380};
    for (const Orientation o : orientations(false)) {
        EXPECT_EQ(oriented(d, o).volume(), d.volume()) << to_string(o);
    }
}

TEST(Rng, SplitMixIsDeterministicAndInRange) {
    SplitMix64 a(99);
    SplitMix64 b(99);
    for (int i = 0; i < 1000; ++i) {
        const auto x = a.between(-5, 5);
        EXPECT_EQ(x, b.between(-5, 5));
        EXPECT_GE(x, -5);
        EXPECT_LE(x, 5);
    }
    SplitMix64 c(1);
    EXPECT_EQ(c.next(), 0x910A2DEC89025CC1ULL);  // reference value for seed 1
}

TEST(Result, HoldsValueOrError) {
    Result<int> ok(5);
    Result<int> bad(Error{"nope"});
    EXPECT_TRUE(ok);
    EXPECT_EQ(ok.value(), 5);
    EXPECT_FALSE(bad);
    EXPECT_EQ(bad.error().message, "nope");
}

TEST(Axles, EmptyRigSitsOnTareOnly) {
    const TrailerSpec t = curtainsider();
    const AxleLoads a = compute_axle_loads(t, 0.0, 0.0);
    EXPECT_NEAR(a.gross_kg, t.steer_tare_kg + t.drive_tare_kg + t.trailer_tare_kg, 1e-6);
    EXPECT_TRUE(a.within(t.limits));
}

TEST(Axles, LoadsBalanceAndMatchHandCalculation) {
    const TrailerSpec t = curtainsider();
    // 20 t of cargo centred over the middle of the deck (6,800 mm).
    const AxleLoads a = compute_axle_loads(t, 20000.0, 20000.0 * 6800.0);
    // Moment about the kingpin: 20000 * 5600 + 7000 * 6000 = 154e6 kg mm over an 8,600 mm span.
    EXPECT_NEAR(a.trailer_group_kg, 154e6 / 8600.0, 1e-6);
    EXPECT_NEAR(a.kingpin_kg + a.trailer_group_kg, 27000.0, 1e-6);
    EXPECT_NEAR(a.gross_kg, 20000.0 + 7000.0 + 8600.0, 1e-6);
    EXPECT_NEAR(a.steer_kg - t.steer_tare_kg, a.kingpin_kg * 700.0 / 3800.0, 1e-6);
}

TEST(Axles, NoseHeavyLoadOverloadsTractorAndShiftFixesIt) {
    const TrailerSpec t = curtainsider();
    const double cargo = 24000.0;
    const double moment = cargo * 4500.0;  // everything packed against the headboard
    const AxleLoads before = compute_axle_loads(t, cargo, moment);
    EXPECT_GT(before.steer_kg, t.limits.steer_kg);
    const ShiftChoice s = best_shift(t, cargo, moment, 4000);
    EXPECT_GT(s.shift, 0);
    EXPECT_TRUE(s.loads.within(t.limits));
    EXPECT_LT(s.loads.max_utilisation(t.limits), before.max_utilisation(t.limits));
}

TEST(Axles, ShiftIsZeroWhenThereIsNoSlack) {
    const TrailerSpec t = curtainsider();
    const ShiftChoice s = best_shift(t, 10000.0, 10000.0 * 6800.0, 0);
    EXPECT_EQ(s.shift, 0);
}

TEST(Axles, TrailerLookupByName) {
    EXPECT_TRUE(trailer_by_name("curtainsider").has_value());
    EXPECT_EQ(trailer_by_name("reefer")->internal.height, 2500);
    EXPECT_FALSE(trailer_by_name("flatbed").has_value());
}
