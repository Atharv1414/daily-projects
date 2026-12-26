#include "buildbook/encoder.hpp"

#include <gtest/gtest.h>

#include <bit>

#include "buildbook/solver.hpp"
#include "support.hpp"

namespace buildbook {
namespace {

// The literal for a condition must be true exactly when the direct evaluator says it holds, for
// every legal vehicle and every kind of expression.
TEST(Encoder, LiteralsMeanWhatTheEvaluatorSays) {
    std::size_t compared = 0;
    for (std::uint64_t seed = 0; seed < 40; ++seed) {
        const Rulebook book = testing::random_book(seed, 6);
        Encoder encoder(book);
        std::vector<Lit> lits;
        for (const Rule& r : book.rules) lits.push_back(encoder.define(*r.condition));
        Solver solver(encoder.cnf());
        Rulebook no_rules = book;
        no_rules.rules.clear();
        for (const Selection& s : testing::all_vehicles(no_rules, testing::kDay)) {
            std::vector<Lit> assume;
            for (std::size_t i = 0; i < book.options.size(); ++i) {
                const auto id = static_cast<OptionId>(i);
                assume.emplace_back(id, !s.has(id));
            }
            ASSERT_EQ(solver.solve(assume), Result::Sat);
            for (std::size_t r = 0; r < lits.size(); ++r) {
                ASSERT_EQ(solver.model(lits[r]), holds(book, *book.rules[r].condition, s))
                    << "seed " << seed << ": " << book.to_text(*book.rules[r].condition);
                ++compared;
            }
        }
    }
    EXPECT_GT(compared, 50'000U);
}

TEST(Encoder, RequiredRulesAllowExactlyTheLegalVehicles) {
    for (std::uint64_t seed = 100; seed < 160; ++seed) {
        const Rulebook book = testing::random_book(seed, 3);
        Encoder encoder(book);
        for (const Rule& r : book.rules) encoder.require(*r.condition);
        Solver solver(encoder.cnf());
        std::size_t found = 0;
        while (solver.solve() == Result::Sat) {
            ++found;
            Clause not_again;
            for (Var v = 0; v < book.options.size(); ++v)
                not_again.emplace_back(v, solver.model(v));
            solver.add_clause(not_again);
        }
        ASSERT_EQ(found, testing::all_vehicles(book, testing::kDay).size()) << seed;
    }
}

struct Threshold {
    std::uint32_t inputs;
    std::int64_t limit;
};
class AtMost : public ::testing::TestWithParam<Threshold> {};
TEST_P(AtMost, CountsCorrectlyInBothDirections) {
    const auto [inputs, limit] = GetParam();
    Rulebook book;
    const FamilyId f = book.add_family("F", "F", Choice::Any);
    for (std::uint32_t i = 0; i < inputs; ++i) book.add_option(f, "O" + std::to_string(i), "o");
    Encoder encoder(book);
    std::vector<Lit> lits;
    for (Var v = 0; v < inputs; ++v) lits.emplace_back(v);
    const Lit within = encoder.at_most(lits, limit);
    Solver solver(encoder.cnf());
    for (std::uint32_t bits = 0; bits < (1U << inputs); ++bits) {
        std::vector<Lit> assume;
        for (Var v = 0; v < inputs; ++v) assume.emplace_back(v, ((bits >> v) & 1U) == 0);
        ASSERT_EQ(solver.solve(assume), Result::Sat);
        ASSERT_EQ(solver.model(within), std::popcount(bits) <= limit);
    }
}
INSTANTIATE_TEST_SUITE_P(Limits, AtMost,
                         ::testing::Values(Threshold{6, 0}, Threshold{6, 1}, Threshold{6, 3},
                                           Threshold{6, 5}, Threshold{6, 6}, Threshold{1, 0}),
                         [](const auto& test) {
                             return std::to_string(test.param.limit) + "Of" +
                                    std::to_string(test.param.inputs);
                         });

TEST(Encoder, AnImpliedLimitNeverLetsTooManyThrough) {
    Rulebook book;
    const FamilyId f = book.add_family("F", "F", Choice::Any);
    for (int i = 0; i < 6; ++i) book.add_option(f, "O" + std::to_string(i), "o", 5 + i);
    Encoder exact(book);
    Encoder implied(book);
    exact.cnf().add({exact.define(*Expr::mass_at_most(20))});
    implied.cnf().add({implied.define(*Expr::mass_at_most(20), Encoder::Meaning::Implied)});
    EXPECT_LT(implied.cnf().clauses.size(), exact.cnf().clauses.size());
    Solver a(exact.cnf());
    Solver b(implied.cnf());
    for (std::uint32_t bits = 0; bits < 64; ++bits) {
        std::vector<Lit> assume;
        for (Var v = 0; v < 6; ++v) assume.emplace_back(v, ((bits >> v) & 1U) == 0);
        ASSERT_EQ(a.solve(assume), b.solve(assume)) << bits;
    }
}

TEST(Encoder, EqualBudgetsShareTheirPartOfTheDiagram) {
    // 40 accessories of 10 kg: only every tenth kilogram matters, so the diagram stays small.
    Rulebook book;
    const FamilyId f = book.add_family("F", "F", Choice::Any);
    for (int i = 0; i < 40; ++i) book.add_option(f, "O" + std::to_string(i), "o", 10);
    Encoder encoder(book);
    (void)encoder.define(*Expr::mass_at_most(205));
    EXPECT_LT(encoder.cnf().vars, 40U + 1U + 21U * 21U);
}

}  // namespace
}  // namespace buildbook
