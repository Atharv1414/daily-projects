#include "cat/exposure.hpp"

#include <gtest/gtest.h>

#include <sstream>

namespace {

constexpr const char* kHeader =
    "id,cell,construction,occupancy,buildings_si,contents_si,floor_height_m,deductible,limit\n";

cat::Result<cat::Portfolio> parse(const std::string& body, std::uint32_t cells = 100) {
    std::istringstream in(std::string(kHeader) + body);
    return cat::read_portfolio_csv(in, cells);
}

}  // namespace

TEST(PortfolioCsv, RoundTripsEveryField) {
    cat::Portfolio p;
    p.locations.push_back({0, 5, cat::Construction::Timber, cat::Occupancy::Residential, 250000,
                           60000, 0.25, 500, 310000});
    p.locations.push_back({1, 99, cat::Construction::Steel, cat::Occupancy::Commercial, 1.5e6, 8e5,
                           0.1, 10000, 2.3e6});
    std::ostringstream out;
    cat::write_portfolio_csv(out, p.locations);
    std::istringstream in(out.str());
    const auto back = cat::read_portfolio_csv(in, 100);
    ASSERT_TRUE(back.ok()) << back.error().message;
    ASSERT_EQ(back.value().locations.size(), 2U);
    const auto& l = back.value().locations[1];
    EXPECT_EQ(l.construction, cat::Construction::Steel);
    EXPECT_EQ(l.occupancy, cat::Occupancy::Commercial);
    EXPECT_DOUBLE_EQ(l.contents_si, 8e5);
    EXPECT_DOUBLE_EQ(back.value().total_sum_insured(), 250000 + 60000 + 1.5e6 + 8e5);
}

TEST(PortfolioCsv, SkipsBlankAndCommentLinesAndWindowsLineEnds) {
    const auto r = parse("# a note\n\n0,1,masonry,residential,100000,20000,0.2,250,120000\r\n");
    ASSERT_TRUE(r.ok()) << r.error().message;
    EXPECT_EQ(r.value().locations.size(), 1U);
}

struct BadRow {
    const char* row;
    const char* message;
};

class PortfolioCsvErrors : public ::testing::TestWithParam<BadRow> {};

TEST_P(PortfolioCsvErrors, NamesTheLineAndTheProblem) {
    const auto r = parse("0,1,masonry,residential,100000,20000,0.2,250,120000\n" +
                         std::string(GetParam().row) + "\n");
    ASSERT_FALSE(r.ok());
    EXPECT_NE(r.error().message.find("line 3"), std::string::npos) << r.error().message;
    EXPECT_NE(r.error().message.find(GetParam().message), std::string::npos) << r.error().message;
}

INSTANTIATE_TEST_SUITE_P(
    Rows, PortfolioCsvErrors,
    ::testing::Values(BadRow{"1,1,masonry,residential,1,2", "expected 9 fields"},
                      BadRow{"x,1,masonry,residential,1,1,0.2,0,2", "bad id"},
                      BadRow{"1,1,straw,residential,1,1,0.2,0,2", "unknown construction"},
                      BadRow{"1,1,masonry,castle,1,1,0.2,0,2", "unknown occupancy"},
                      BadRow{"1,1,masonry,residential,lots,1,0.2,0,2", "bad number"},
                      BadRow{"1,500,masonry,residential,1,1,0.2,0,2", "off the grid"},
                      BadRow{"1,1,masonry,residential,-5,1,0.2,0,2", "buildings_si"},
                      BadRow{"1,1,masonry,residential,0,0,0.2,0,2", "nothing is insured"},
                      BadRow{"1,1,masonry,residential,1,1,9,0,2", "floor_height_m"},
                      BadRow{"1,1,masonry,residential,1,1,0.2,0,0", "limit"},
                      BadRow{"0,1,masonry,residential,1,1,0.2,0,2", "duplicate id 0"}),
    [](const auto& param_info) { return "case" + std::to_string(param_info.index); });

TEST(PortfolioCsv, RejectsWrongHeaderAndEmptyFiles) {
    std::istringstream empty("");
    EXPECT_FALSE(cat::read_portfolio_csv(empty, 10).ok());
    std::istringstream wrong("id,cell\n");
    const auto r = cat::read_portfolio_csv(wrong, 10);
    ASSERT_FALSE(r.ok());
    EXPECT_NE(r.error().message.find("line 1"), std::string::npos);
    std::istringstream header_only(kHeader);
    EXPECT_FALSE(cat::read_portfolio_csv(header_only, 10).ok());
}

TEST(CellIndex, FindsEveryLocationInItsCellOnly) {
    std::vector<cat::Location> locs(6);
    const std::uint32_t cells[] = {3, 0, 3, 7, 3, 0};
    for (std::uint32_t i = 0; i < 6; ++i) {
        locs[i].id = i;
        locs[i].cell = cells[i];
    }
    const cat::CellIndex index(locs, 8);
    EXPECT_EQ(index.cell_count(), 8U);
    const auto three = index.in_cell(3);
    ASSERT_EQ(three.size(), 3U);
    EXPECT_EQ(three[0], 0U);
    EXPECT_EQ(three[1], 2U);
    EXPECT_EQ(three[2], 4U);
    EXPECT_EQ(index.in_cell(0).size(), 2U);
    EXPECT_TRUE(index.in_cell(5).empty());
    EXPECT_TRUE(index.in_cell(99).empty());  // off the grid: empty, not a crash
}
