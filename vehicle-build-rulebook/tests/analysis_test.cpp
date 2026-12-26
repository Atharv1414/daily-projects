#include "buildbook/analysis.hpp"

#include <gtest/gtest.h>

#include <algorithm>
#include <limits>
#include <sstream>

#include "buildbook/generator.hpp"
#include "buildbook/parser.hpp"
#include "buildbook/report.hpp"
#include "support.hpp"

namespace buildbook {
namespace {

using testing::all_vehicles;
using testing::kDay;

Rulebook sample() {
    return load_rulebook(std::string(BUILDBOOK_DATA_DIR) + "/harrock_carrier.rules");
}

// Families whose choice differs; accessories count one each.
std::size_t distance(const Rulebook& book, const Selection& a, const Selection& b) {
    std::size_t changes = 0;
    for (const Family& f : book.families) {
        std::size_t differ = 0;
        for (const OptionId id : f.options) differ += a.has(id) != b.has(id) ? 1U : 0U;
        changes += f.choice == Choice::Any ? differ : (differ > 0 ? 1U : 0U);
    }
    return changes;
}

TEST(Guide, MatchesTryingEveryVehicle) {
    for (std::uint64_t seed = 0; seed < 120; ++seed) {
        const Rulebook book = testing::random_book(seed, 2);
        const std::vector<Selection> vehicles = all_vehicles(book, kDay);
        Analyser analyser(book, kDay);
        const std::vector<OptionId> picks{static_cast<OptionId>(seed % book.options.size())};
        const std::vector<Status> got = analyser.guide(picks);
        std::vector<std::size_t> having(book.options.size(), 0);
        std::size_t matching = 0;
        for (const Selection& s : vehicles) {
            if (!s.has(picks[0])) continue;
            ++matching;
            for (const OptionId id : s.ids()) ++having[id];
        }
        ASSERT_EQ(got.empty(), matching == 0) << seed;
        for (std::size_t i = 0; i < got.size(); ++i) {
            const Status expected = having[i] == 0          ? Status::Blocked
                                    : having[i] == matching ? Status::Fixed
                                                            : Status::Open;
            ASSERT_EQ(got[i], expected) << "seed " << seed << " option " << i;
        }
    }
}

TEST(Why, ReasonsAreRealAndNothingInThemIsSpare) {
    std::size_t reasons = 0;
    for (std::uint64_t seed = 0; seed < 150; ++seed) {
        const Rulebook book = testing::random_book(seed, 4);
        Analyser analyser(book, kDay);
        const std::vector<OptionId> picks{0, 3, 5};
        const auto why = analyser.why_impossible(picks);
        // Is there a vehicle with these picks that obeys just these rules?
        const auto exists = [&](const std::vector<OptionId>& with,
                                const std::vector<RuleId>& rules) {
            Rulebook part = book;
            part.rules.clear();
            for (const RuleId r : rules) part.rules.push_back(book.rules[r]);
            return std::ranges::any_of(all_vehicles(part, kDay), [&](const Selection& s) {
                return std::ranges::all_of(with, [&](OptionId id) { return s.has(id); });
            });
        };
        ASSERT_EQ(!why.has_value(), exists(picks, analyser.rules())) << seed;
        if (!why) continue;
        ++reasons;
        ASSERT_FALSE(exists(why->picked, why->rules)) << seed;
        for (std::size_t i = 0; i < why->picked.size(); ++i) {
            std::vector<OptionId> fewer = why->picked;
            fewer.erase(fewer.begin() + static_cast<std::ptrdiff_t>(i));
            ASSERT_TRUE(exists(fewer, why->rules)) << seed;
        }
        for (std::size_t i = 0; i < why->rules.size(); ++i) {
            std::vector<RuleId> fewer = why->rules;
            fewer.erase(fewer.begin() + static_cast<std::ptrdiff_t>(i));
            ASSERT_TRUE(exists(why->picked, fewer)) << seed;
        }
        ASSERT_TRUE(analyser.certify(*why).valid) << seed;
    }
    EXPECT_GT(reasons, 40U);
}

TEST(Repair, ChangesAsFewFamiliesAsPossible) {
    std::size_t repaired = 0;
    for (std::uint64_t seed = 0; seed < 120; ++seed) {
        const Rulebook book = testing::random_book(seed, 3);
        const std::vector<Selection> vehicles = all_vehicles(book, kDay);
        Analyser analyser(book, kDay);
        Selection order(book.options.size());
        for (const OptionId id : {1U, 4U, 5U, 8U, 10U}) order.set(id);
        const auto fix = analyser.repair(order);
        ASSERT_EQ(fix.has_value(), !vehicles.empty()) << seed;
        if (!fix) continue;
        std::size_t best = std::numeric_limits<std::size_t>::max();
        for (const Selection& s : vehicles) best = std::min(best, distance(book, order, s));
        ASSERT_EQ(distance(book, order, fix->build), best) << seed;
        ASSERT_NE(std::ranges::find(vehicles, fix->build), vehicles.end()) << seed;
        ASSERT_EQ(fix->changes.size(), best) << seed;
        repaired += best > 0 ? 1U : 0U;
    }
    EXPECT_GT(repaired, 60U);
}

TEST(Repair, ABuildableOrderIsLeftAlone) {
    const Rulebook book = sample();
    Analyser analyser(book, kDay);
    const Selection order =
        parse_selection(book, "PANEL L2 H2 D150 FWD MAN6 SRW SD1 RD180 ADAS1 AIRCON");
    ASSERT_TRUE(broken_rules(book, order, analyser.rules()).empty());
    EXPECT_TRUE(analyser.repair(order)->changes.empty());
}

TEST(Repair, KeepsOneOfTwoEnginesOrderedByMistake) {
    const Rulebook book = sample();
    Analyser analyser(book, kDay);
    const Selection order = parse_selection(book, "PANEL L2 H2 D120 D150 FWD MAN6 SRW ADAS1 RD180");
    const auto fix = analyser.repair(order);
    ASSERT_EQ(fix->changes.size(), 1U);
    EXPECT_TRUE(fix->changes[0].remove.has_value());
    EXPECT_FALSE(fix->changes[0].add.has_value());
}

TEST(Health, RedundantRulesCanAllBeDeletedTogether) {
    for (std::uint64_t seed = 0; seed < 60; ++seed) {
        const Rulebook book = testing::random_book(seed, 5);
        const std::vector<Selection> before = all_vehicles(book, kDay);
        if (before.empty()) continue;
        Analyser analyser(book, kDay);
        const Health h = analyser.health();
        Rulebook trimmed = book;
        trimmed.rules.clear();
        for (std::size_t r = 0; r < book.rules.size(); ++r) {
            const bool drop = std::ranges::any_of(h.redundant, [&](const RedundantRule& x) {
                return x.rule == static_cast<RuleId>(r);
            });
            if (!drop) trimmed.rules.push_back(book.rules[r]);
        }
        ASSERT_EQ(all_vehicles(trimmed, kDay), before) << seed;
        for (std::size_t r = 0; r < trimmed.rules.size(); ++r) {  // and no more than those
            Rulebook less = trimmed;
            less.rules.erase(less.rules.begin() + static_cast<std::ptrdiff_t>(r));
            ASSERT_NE(all_vehicles(less, kDay), before) << seed;
        }
    }
}

TEST(Health, ContradictoryRulesAreNamed) {
    const Rulebook book = parse_rulebook(R"(rulebook "T"
        family E "Engine" one { A "a" B "b" }
        family X "Extras" any { P "p" Q "q" }
        rule R1 "fine": P -> Q;
        rule R2 "needs P": A | B -> P;
        rule R3 "never Q": !Q;)");
    Analyser analyser(book, kDay);
    const Health h = analyser.health();
    ASSERT_TRUE(h.nothing_buildable.has_value());
    EXPECT_EQ(h.nothing_buildable->rules, (std::vector<RuleId>{0, 1, 2}));
    EXPECT_TRUE(analyser.certify(*h.nothing_buildable).valid);
    std::ostringstream out;
    EXPECT_FALSE(print_health(out, analyser, kDay, true));
    EXPECT_NE(out.str().find("NOTHING CAN BE BUILT"), std::string::npos);
}

TEST(Health, FindsEveryPlantedFaultInALargeBook) {
    GeneratorOptions options;
    options.families = 25;
    options.rules = 350;
    options.planted_dead = 5;
    options.planted_redundant = 12;
    const GeneratedBook g = generate_book(options);
    Analyser analyser(g.book, kDay);
    const Health h = analyser.health();
    ASSERT_FALSE(h.nothing_buildable.has_value());
    std::vector<OptionId> dead;
    for (const DeadOption& d : h.dead) dead.push_back(d.option);
    std::vector<OptionId> planted = g.dead;
    std::ranges::sort(planted);
    EXPECT_EQ(dead, planted);
    for (const RuleId id : g.redundant) {
        EXPECT_TRUE(
            std::ranges::any_of(h.redundant, [&](const RedundantRule& r) { return r.rule == id; }));
    }
    for (const DeadOption& d : h.dead) EXPECT_TRUE(analyser.certify(d.why).valid);
}

TEST(Certify, RejectsAConflictThatIsNotOne) {
    const Rulebook book = sample();
    const Analyser analyser(book, kDay);
    Conflict made_up;
    made_up.picked = {*book.find_option("PANEL")};
    EXPECT_FALSE(analyser.certify(made_up).valid);
}

TEST(Sample, RedundantRulesAreExplained) {
    const Rulebook book = sample();
    Analyser analyser(book, kDay);
    const Health h = analyser.health();
    EXPECT_TRUE(h.dead.empty());
    ASSERT_EQ(h.redundant.size(), 2U);
    const auto codes = [&](const RedundantRule& r) {
        std::string out = book.rules[r.rule].code + " <-";
        for (const RuleId by : r.implied_by) out += " " + book.rules[by].code;
        return out;
    };
    EXPECT_EQ(codes(h.redundant[0]), "T05 <- P04 P06");
    EXPECT_EQ(codes(h.redundant[1]), "X10 <- X08 X09");
}

TEST(Changes, ExamplesReallyChangeSides) {
    const Rulebook book = sample();
    const Date before = kDay;
    const Date after = *parse_date("2027-07-01");
    const auto buildable = [&](const Selection& s, Date d) {
        return broken_families(book, s).empty() &&
               broken_rules(book, s, book.active_rules(d)).empty();
    };
    const std::vector<RuleEffect> effects = compare_dates(book, before, after);
    ASSERT_EQ(effects.size(), 5U);
    for (const RuleEffect& e : effects) {
        ASSERT_TRUE(e.example.has_value());
        EXPECT_TRUE(buildable(*e.example, e.starts ? before : after));
        EXPECT_FALSE(holds(book, *book.rules[e.rule].condition, *e.example));
        EXPECT_FALSE(buildable(*e.example, e.starts ? after : before));
    }
}

TEST(Changes, ARuleOthersAlreadyImplyAffectsNobody) {
    const Rulebook book = parse_rulebook(R"(rulebook "T"
        family X "Extras" any { P "p" Q "q" S "s" }
        rule R1 "a": P -> Q;
        rule R2 "b": Q -> S;
        rule R3 "c": P -> S from 2027-03-01;)");
    const auto effects = compare_dates(book, kDay, *parse_date("2027-03-01"));
    ASSERT_EQ(effects.size(), 1U);
    EXPECT_FALSE(effects[0].example.has_value());
}

TEST(Changes, DatesAreTheDaysTheRulesReallySwitch) {
    std::vector<std::string> days;
    for (const Date d : change_dates(sample())) days.push_back(to_string(d));
    EXPECT_EQ(days, (std::vector<std::string>{"2027-03-01", "2027-07-01"}));
}

TEST(Report, BlockedOptionsComeWithTheirRule) {
    const Rulebook book = sample();
    Analyser analyser(book, kDay);
    std::ostringstream out;
    print_guide(out, analyser, parse_selection(book, "EV75"));
    EXPECT_NE(out.str().find("no     L1 (Short, 3.0 m wheelbase)  <- EV75 P05"), std::string::npos);
    EXPECT_NE(out.str().find("MUST   FWD"), std::string::npos);
}

TEST(Report, GroupsDigits) {
    EXPECT_EQ(grouped("7"), "7");
    EXPECT_EQ(grouped("1000"), "1,000");
    EXPECT_EQ(grouped("27712236"), "27,712,236");
}

TEST(Generator, SameSeedSameBookAndOrders) {
    const GeneratedBook a = generate_book({});
    const GeneratedBook b = generate_book({});
    EXPECT_EQ(a.book.to_text(), b.book.to_text());
    EXPECT_EQ(generate_orders(a.book, a.anchors, 50, 3), generate_orders(b.book, b.anchors, 50, 3));
}

}  // namespace
}  // namespace buildbook
