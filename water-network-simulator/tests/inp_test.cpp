#include "hyd/inp.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <sstream>

#include "hyd/generator.hpp"
#include "hyd/solver.hpp"

namespace hyd {
namespace {

constexpr const char* kSmall = R"([TITLE]
Two streets
[JUNCTIONS]
;id elev demand pattern
J1  10  2.5
J2  12  1.0  night
[RESERVOIRS]
R1  60
[TANKS]
T1  40 2 0.5 4 10 0
[PIPES]
P1 R1 J1 500 200 120 0.5 Open
P2 J1 J2 300 100 110 0 CV     ; check valve
P3 J2 T1 200 100 110
[PUMPS]
PU1 R1 J2 HEAD C1
[VALVES]
V1 J1 J2 100 PRV 25 0
[CURVES]
C1 10 30
[PATTERNS]
1 1.0 1.2
night 0.5
[EMITTERS]
J1 0.2
[STATUS]
PU1 Closed
[CONTROLS]
LINK PU1 OPEN IF NODE T1 BELOW 1.5
[TIMES]
Duration 24:00
Hydraulic Timestep 0:30
Pattern Timestep 2
[OPTIONS]
Units LPS
Headloss H-W
[COORDINATES]
J1 100 200
;@customers J1 14
;@valve P1 J1
[END]
)";

InpResult parse(const std::string& text) {
    std::istringstream in(text);
    return read_inp(in);
}

std::string with(std::string text, const std::string& from, const std::string& to) {
    const auto at = text.find(from);
    EXPECT_NE(at, std::string::npos) << from;
    return text.replace(at, from.size(), to);
}

TEST(Inp, ReadsEverySectionIntoSiUnits) {
    const auto result = parse(kSmall);
    for (const auto& e : result.errors) ADD_FAILURE() << e.line << ": " << e.message;
    const auto& net = result.network;
    EXPECT_EQ(net.title, "Two streets");
    ASSERT_EQ(net.nodes.size(), 4U);
    const auto& j1 = net.nodes[*net.find_node("J1")];
    EXPECT_DOUBLE_EQ(j1.base_demand, 0.0025);
    EXPECT_DOUBLE_EQ(j1.emitter, 0.0002);
    EXPECT_EQ(j1.customers, 14);
    EXPECT_DOUBLE_EQ(j1.y, 200.0);
    EXPECT_DOUBLE_EQ(net.nodes[*net.find_node("T1")].max_level, 4.0);
    const auto& p1 = net.links[*net.find_link("P1")];
    EXPECT_DOUBLE_EQ(p1.diameter, 0.2);
    EXPECT_EQ(net.links[*net.find_link("P2")].type, LinkType::CheckValvePipe);
    const auto& pump = net.links[*net.find_link("PU1")];
    EXPECT_EQ(pump.status, LinkStatus::Closed);
    EXPECT_DOUBLE_EQ(pump.curve.shutoff, 40.0);
    EXPECT_NEAR(pump.curve.gain(0.010), 30.0, 1e-9);
    EXPECT_NEAR(pump.curve.gain(0.020), 0.0, 1e-9);
    ASSERT_EQ(net.controls.size(), 1U);
    EXPECT_FALSE(net.controls[0].when_above);
    ASSERT_EQ(net.valves.size(), 1U);
    EXPECT_DOUBLE_EQ(net.times.duration, 86400.0);
    EXPECT_DOUBLE_EQ(net.times.hydraulic_step, 1800.0);
    EXPECT_DOUBLE_EQ(net.times.pattern_step, 7200.0);
}

TEST(Inp, AppliesNamedAndDefaultPatterns) {
    const auto result = parse(kSmall);
    const auto& net = result.network;
    const auto j1 = *net.find_node("J1");
    const auto j2 = *net.find_node("J2");
    EXPECT_DOUBLE_EQ(net.demand_at(j1, 0.0), 0.0025);
    EXPECT_DOUBLE_EQ(net.demand_at(j1, 7200.0), 0.0030);
    EXPECT_DOUBLE_EQ(net.demand_at(j1, 14400.0), 0.0025) << "patterns repeat";
    EXPECT_DOUBLE_EQ(net.demand_at(j2, 7200.0), 0.0005);
}

TEST(Inp, ReportsEveryBadLineWithItsNumber) {
    auto text = with(kSmall, "J1  10  2.5", "J1  ten  2.5");
    text = with(text, "P3 J2 T1 200 100 110", "P3 J2 T9 200 100 110");
    const auto result = parse(text);
    EXPECT_FALSE(result.ok());
    const auto mentions = [&](std::size_t line, const std::string& words) {
        return std::ranges::any_of(result.errors, [&](const InpIssue& e) {
            return e.line == line && e.message.find(words) != std::string::npos;
        });
    };
    EXPECT_TRUE(mentions(5, "'ten' is not a number"));
    EXPECT_TRUE(mentions(14, "unknown node 'T9'"));
}

struct BadCase {
    const char* name;
    const char* from;
    const char* to;
    const char* message;
};

class BadInp : public testing::TestWithParam<BadCase> {};

TEST_P(BadInp, IsRefusedWithAReason) {
    const auto& c = GetParam();
    const auto result = parse(with(kSmall, c.from, c.to));
    ASSERT_FALSE(result.ok());
    EXPECT_NE(result.errors.front().message.find(c.message), std::string::npos)
        << result.errors.front().message;
}

INSTANTIATE_TEST_SUITE_P(
    All, BadInp,
    testing::Values(
        BadCase{"gallons", "Units LPS", "Units GPM", "units must be LPS"},
        BadCase{"darcy", "Headloss H-W", "Headloss D-W", "head loss must be H-W"},
        BadCase{"duplicate", "J2  12  1.0  night", "J1  12  1.0  night", "duplicate node id"},
        BadCase{"no_length", "P1 R1 J1 500", "P1 R1 J1 0", "pipe P1 needs positive length"},
        BadCase{"short_line", "R1  60", "R1", "expected at least 2 fields"},
        BadCase{"tank_level", "T1  40 2 0.5 4", "T1  40 9 0.5 4", "starts outside its level"},
        BadCase{"pattern", "1.0  night", "1.0  dusk", "unknown pattern 'dusk'"},
        BadCase{"curve", "HEAD C1", "HEAD C9", "unknown curve 'C9'"},
        BadCase{"valve_type", "PRV 25", "PSV 25", "only PRV valves"},
        BadCase{"control", "BELOW 1.5", "AT 1.5", "ABOVE|BELOW"},
        BadCase{"valve_place", ";@valve P1 J1", ";@valve P1 J2", "does not meet node"},
        BadCase{"customers", ";@customers J1 14", ";@customers J1 1.5", "whole number"},
        BadCase{"infinite", "P1 R1 J1 500", "P1 R1 J1 inf", "is not a number"}),
    [](const auto& instance) { return std::string{instance.param.name}; });

TEST(Inp, WarnsAboutSectionsItDoesNotModel) {
    const auto result = parse(std::string{"[QUALITY]\nJ1 0.5\n"} + kSmall);
    EXPECT_TRUE(result.ok());
    ASSERT_EQ(result.warnings.size(), 1U);
    EXPECT_NE(result.warnings[0].message.find("[QUALITY]"), std::string::npos);
}

TEST(Inp, AcceptsWindowsLineEndings) {
    std::string text;
    for (const char* c = kSmall; *c != '\0'; ++c) {
        if (*c == '\n') text += '\r';
        text += *c;
    }
    EXPECT_TRUE(parse(text).ok());
}

TEST(Inp, MissingFileIsAnErrorNotACrash) {
    const auto result = read_inp_file("/no/such/file.inp");
    ASSERT_EQ(result.errors.size(), 1U);
}

TEST(Inp, WrittenTownReadsBackWithTheSameHydraulics) {
    const auto original = make_town({.columns = 6, .rows = 5});
    std::ostringstream out;
    write_inp(out, original);
    const auto copy = parse(out.str());
    ASSERT_TRUE(copy.ok()) << copy.errors.front().message;
    EXPECT_EQ(copy.network.valves.size(), original.valves.size());
    EXPECT_EQ(copy.network.controls.size(), original.controls.size());
    EXPECT_EQ(copy.network.total_customers(), original.total_customers());
    HydraulicSolver a(original);
    HydraulicSolver b(copy.network);
    const auto x = a.solve(Conditions::from(original, 1.4));
    const auto y = b.solve(Conditions::from(copy.network, 1.4));
    for (std::size_t n = 0; n < original.nodes.size(); ++n) {
        const auto m = *copy.network.find_node(original.nodes[n].id);
        EXPECT_NEAR(x.head[n], y.head[m], 1e-5) << original.nodes[n].id;
    }
}

}  // namespace
}  // namespace hyd
