#include "tlp/io.hpp"

#include <gtest/gtest.h>

#include <string>

#include "test_helpers.hpp"

using namespace tlp;
using tlp::test::make_item;

namespace {

std::string manifest(const std::string& rows) { return std::string(kManifestHeader) + "\n" + rows; }

}  // namespace

TEST(Manifest, ParsesRowsAndFlags) {
    const auto r = parse_manifest(
        manifest("PF1101,UKP-AMB,Ambient grocery,2,1200,1000,1400,520,600,upright,1\n"
                 "# comment lines are ignored\n"
                 "PF1102,CTN-SNK,Crisps,4,600,400,380,4.5,0,fragile,2\r\n"));
    ASSERT_TRUE(r) << r.error().message;
    ASSERT_EQ(r.value().size(), 2U);
    EXPECT_TRUE(r.value()[0].upright);
    EXPECT_TRUE(r.value()[1].fragile);
    EXPECT_DOUBLE_EQ(r.value()[1].weight_kg, 4.5);
    EXPECT_EQ(expand(r.value()).size(), 6U);
    EXPECT_EQ(expand(r.value())[2].id, "PF1102-CTN-SNK-1");
}

struct BadRow {
    std::string row;
    std::string expected;
};

class ManifestErrors : public ::testing::TestWithParam<BadRow> {};

TEST_P(ManifestErrors, ReportLineAndColumn) {
    const auto r = parse_manifest(manifest(GetParam().row));
    ASSERT_FALSE(r);
    EXPECT_NE(r.error().message.find(GetParam().expected), std::string::npos) << r.error().message;
    EXPECT_NE(r.error().message.find("line 2"), std::string::npos) << r.error().message;
}

INSTANTIATE_TEST_SUITE_P(
    Rows, ManifestErrors,
    ::testing::Values(BadRow{"A,B,C,0,1200,1000,1000,100,0,,1", "qty"},
                      BadRow{"A,B,C,1,-5,1000,1000,100,0,,1", "length_mm"},
                      BadRow{"A,B,C,1,1200,1000,abc,100,0,,1", "height_mm"},
                      BadRow{"A,B,C,1,1200,1000,1000,0,0,,1", "weight_kg"},
                      BadRow{"A,B,C,1,1200,1000,1000,100,0,squashy,1", "unknown flag"},
                      BadRow{"A,B,C,1,1200,1000,1000,100,0,,0", "drop"},
                      BadRow{"A,B,C,1,1200,1000,1000,100,0,1", "expected 11 fields"},
                      BadRow{"A,B,\"C, D\",1,1200,1000,1000,100,0,,1", "quoted"},
                      BadRow{",B,C,1,1200,1000,1000,100,0,,1", "must not be empty"}),
    [](const ::testing::TestParamInfo<BadRow>& info) {
        return "case" + std::to_string(info.index);
    });

TEST(Manifest, RejectsWrongHeaderAndEmptyInput) {
    EXPECT_FALSE(parse_manifest("sku,qty\nA,1\n"));
    EXPECT_FALSE(parse_manifest(""));
}

TEST(Manifest, WriteThenParseRoundTrips) {
    const auto lines = generate_manifest(curtainsider(), {5, 3, 0.8});
    const auto r = parse_manifest(write_manifest(lines));
    ASSERT_TRUE(r) << r.error().message;
    ASSERT_EQ(r.value().size(), lines.size());
    for (std::size_t i = 0; i < lines.size(); ++i) {
        EXPECT_EQ(r.value()[i].dims, lines[i].dims);
        EXPECT_EQ(r.value()[i].qty, lines[i].qty);
        EXPECT_EQ(r.value()[i].drop, lines[i].drop);
    }
}

TEST(Generator, IsDeterministicAndRespectsPayload) {
    const auto t = curtainsider();
    const auto a = generate_manifest(t, {42, 4, 1.0});
    const auto b = generate_manifest(t, {42, 4, 1.0});
    EXPECT_EQ(write_manifest(a), write_manifest(b));
    double kg = 0.0;
    int max_drop = 0;
    for (const auto& m : a) {
        kg += m.weight_kg * m.qty;
        max_drop = std::max(max_drop, m.drop);
    }
    EXPECT_LE(kg, t.max_payload_kg);
    EXPECT_EQ(max_drop, 4);
    EXPECT_NE(write_manifest(a), write_manifest(generate_manifest(t, {43, 4, 1.0})));
}

TEST(Validator, AcceptsAHandBuiltLegalPlan) {
    const auto t = curtainsider();
    std::vector<Item> items{make_item("A", {1200, 1000, 1000}, 300, 500),
                            make_item("B", {1200, 1000, 1000}, 200, 0)};
    Plan p;
    p.placements = {{0, Box{{0, 0, 0}, {1200, 1000, 1000}}, Orientation::kLWH},
                    {1, Box{{0, 0, 1000}, {1200, 1000, 1000}}, Orientation::kLWH}};
    EXPECT_TRUE(validate(items, t, p, 0.75).empty());
}

namespace {

bool has(const std::vector<Violation>& v, ViolationKind k) {
    return std::any_of(v.begin(), v.end(), [&](const Violation& x) { return x.kind == k; });
}

}  // namespace

TEST(Validator, CatchesOverlapBoundsAndOrientation) {
    const auto t = curtainsider();
    std::vector<Item> items{make_item("A", {1200, 1000, 1000}, 300, 500),
                            make_item("B", {1200, 1000, 1000}, 200, 0)};
    Plan p;
    p.placements = {{0, Box{{0, 0, 0}, {1200, 1000, 1000}}, Orientation::kLWH},
                    {1, Box{{13000, 600, 0}, {1000, 1200, 1000}}, Orientation::kLHW}};
    p.placements.push_back({1, Box{{500, 500, 0}, {1200, 1000, 1000}}, Orientation::kLWH});
    const auto v = validate(items, t, p, 0.75);
    EXPECT_TRUE(has(v, ViolationKind::kOverlap));
    EXPECT_TRUE(has(v, ViolationKind::kOutOfBounds));
    EXPECT_TRUE(has(v, ViolationKind::kBadOrientation));
}

TEST(Validator, CatchesStackingFaults) {
    const auto t = curtainsider();
    std::vector<Item> items{make_item("GLASS", {1200, 1000, 1000}, 100, 900, 2, true, true),
                            make_item("TOP", {1200, 1000, 1000}, 950, 0, 2),
                            make_item("HALF", {1200, 1000, 500}, 10, 0, 2)};
    Plan p;
    p.placements = {{0, Box{{0, 0, 0}, {1200, 1000, 1000}}, Orientation::kLWH},
                    {1, Box{{0, 0, 1000}, {1200, 1000, 1000}}, Orientation::kLWH},
                    {2, Box{{3000, 0, 400}, {1200, 1000, 500}}, Orientation::kLWH}};
    const auto v = validate(items, t, p, 0.75);
    EXPECT_TRUE(has(v, ViolationKind::kOnFragile));
    EXPECT_TRUE(has(v, ViolationKind::kStackOverload));
    EXPECT_TRUE(has(v, ViolationKind::kUnsupported));
}

TEST(Validator, CatchesDropOrderFaults) {
    const auto t = curtainsider();
    std::vector<Item> items{make_item("D1", {1200, 1000, 1000}, 300, 500, 1),
                            make_item("D2", {1200, 1000, 1000}, 300, 500, 2)};
    Plan p;
    // Drop 2 sits between drop 1 and the doors, and on top of it.
    p.placements = {{0, Box{{0, 0, 0}, {1200, 1000, 1000}}, Orientation::kLWH},
                    {1, Box{{2000, 0, 0}, {1200, 1000, 1000}}, Orientation::kLWH}};
    EXPECT_TRUE(has(validate(items, t, p, 0.75), ViolationKind::kBlocksEarlierDrop));
    p.placements[1].box.min = {0, 0, 1000};
    EXPECT_TRUE(has(validate(items, t, p, 0.75), ViolationKind::kStackedOnEarlierDrop));
}

TEST(Report, TextCsvAndSvgDescribeThePlan) {
    const auto t = curtainsider();
    const auto items = expand(generate_manifest(t, {8, 3, 0.9}));
    PackOptions o;
    o.restarts = 4;
    const Plan p = plan_load(items, t, o);
    const auto text = text_report(items, t, p);
    EXPECT_NE(text.find("Trailer tri-axle"), std::string::npos);
    EXPECT_NE(text.find("Drop"), std::string::npos);
    const auto csv = plan_csv(items, p);
    EXPECT_EQ(static_cast<std::size_t>(std::count(csv.begin(), csv.end(), '\n')),
              p.placements.size() + 1);
    const auto svg = plan_svg(items, t, p);
    EXPECT_EQ(svg.rfind("<svg", 0), 0U);
    EXPECT_NE(svg.find("Drop 3"), std::string::npos);
}
