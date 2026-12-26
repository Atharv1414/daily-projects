#include "buildbook/solver.hpp"

#include <gtest/gtest.h>

#include <algorithm>

#include "buildbook/dimacs.hpp"
#include "support.hpp"

namespace buildbook {
namespace {

bool satisfies(const Solver& solver, const Cnf& cnf) {
    return std::ranges::all_of(cnf.clauses, [&](const Clause& c) {
        return std::ranges::any_of(c, [&](Lit l) { return solver.model(l); });
    });
}

TEST(Literal, PacksVariableAndSign) {
    const Lit a(7, true);
    EXPECT_EQ(a.var(), 7U);
    EXPECT_TRUE(a.negated());
    EXPECT_EQ(~~a, a);
    EXPECT_EQ(a.dimacs(), -8);
    EXPECT_EQ(Lit::from_dimacs(-8), a);
}

TEST(Luby, FollowsTheKnownSequence) {
    const std::vector<std::uint64_t> expected{1, 1, 2, 1, 1, 2, 4, 1, 1, 2, 1, 1, 2, 4, 8, 1};
    for (std::size_t i = 0; i < expected.size(); ++i) EXPECT_EQ(luby(i), expected[i]) << i;
}

TEST(Solver, EmptyFormulaHasASolution) {
    Solver solver;
    EXPECT_EQ(solver.solve(), Result::Sat);
}

TEST(Solver, EmptyClauseIsNeverSatisfied) {
    Solver solver;
    EXPECT_FALSE(solver.add_clause({}));
    EXPECT_EQ(solver.solve(), Result::Unsat);
}

TEST(Solver, IgnoresTautologiesAndRepeats) {
    Solver solver;
    solver.reserve_vars(2);
    const Clause always{Lit(0), Lit(0, true)};
    const Clause repeated{Lit(1), Lit(1), Lit(1)};
    EXPECT_TRUE(solver.add_clause(always));
    EXPECT_TRUE(solver.add_clause(repeated));
    ASSERT_EQ(solver.solve(), Result::Sat);
    EXPECT_TRUE(solver.model(Var{1}));
}

// The main guarantee: agree with trying every assignment, on thousands of random formulas.
TEST(Solver, AgreesWithBruteForce) {
    int impossible = 0;
    for (std::uint64_t seed = 0; seed < 1500; ++seed) {
        const auto vars = static_cast<std::uint32_t>(4 + seed % 8);
        const Cnf cnf = random_3sat(vars, vars * (3 + seed % 4), seed);
        const bool expected = !testing::all_models(cnf).empty();
        Solver solver(cnf);
        const Result got = solver.solve();
        ASSERT_EQ(got == Result::Sat, expected) << "seed " << seed;
        if (expected) {
            ASSERT_TRUE(satisfies(solver, cnf)) << "seed " << seed;
        } else {
            ++impossible;
        }
    }
    EXPECT_GT(impossible, 300);  // the sample is not all easy
}

TEST(Solver, CoreIsImpossibleAndMadeOfAssumptions) {
    int cores = 0;
    for (std::uint64_t seed = 0; seed < 800; ++seed) {
        const Cnf cnf = random_3sat(9, 30, seed);
        const std::vector<std::uint32_t> models = testing::all_models(cnf);
        const auto allowed = [&](const std::vector<Lit>& assume) {
            return std::ranges::any_of(models, [&](std::uint32_t bits) {
                return std::ranges::all_of(
                    assume, [&](Lit l) { return (((bits >> l.var()) & 1U) != 0) != l.negated(); });
            });
        };
        std::vector<Lit> assume;
        for (Var v = 0; v < 6; ++v) assume.emplace_back(v, ((seed >> v) & 1U) != 0);
        Solver solver(cnf);
        const Result got = solver.solve(assume);
        ASSERT_EQ(got == Result::Sat, allowed(assume)) << seed;
        if (got == Result::Unsat) {
            ++cores;
            for (const Lit l : solver.core()) {
                ASSERT_NE(std::ranges::find(assume, l), assume.end());
            }
            ASSERT_FALSE(allowed(solver.core())) << seed;
        }
    }
    EXPECT_GT(cores, 200);
}

TEST(Solver, ContradictoryAssumptionsAreTheirOwnCore) {
    Solver solver;
    solver.reserve_vars(2);
    const std::vector<Lit> assume{Lit(1), Lit(0), Lit(0, true)};
    ASSERT_EQ(solver.solve(assume), Result::Unsat);
    EXPECT_EQ(solver.core().size(), 2U);
    EXPECT_EQ(std::ranges::find(solver.core(), Lit(1)), solver.core().end());
}

TEST(Solver, StaysUsableAfterAnImpossibleAssumption) {
    Solver solver;
    solver.reserve_vars(3);
    solver.add_clause(Clause{Lit(0, true), Lit(1)});
    solver.add_clause(Clause{Lit(1, true), Lit(2)});
    const std::vector<Lit> impossible{Lit(0), Lit(2, true)};
    EXPECT_EQ(solver.solve(impossible), Result::Unsat);
    EXPECT_EQ(solver.solve(), Result::Sat);
    solver.add_clause(Clause{Lit(0)});
    ASSERT_EQ(solver.solve(), Result::Sat);
    EXPECT_TRUE(solver.model(Var{2}));
    solver.add_clause(Clause{Lit(2, true)});
    EXPECT_EQ(solver.solve(), Result::Unsat);
    EXPECT_TRUE(solver.core().empty());
}

struct Setting {
    const char* name;
    bool restarts, delete_learnts, minimise;
};
class SolverSettings : public ::testing::TestWithParam<Setting> {};

TEST_P(SolverSettings, EverySettingGivesTheSameAnswer) {
    SolverOptions options;
    options.restarts = GetParam().restarts;
    options.delete_learnts = GetParam().delete_learnts;
    options.minimise = GetParam().minimise;
    options.first_reduce = 40;  // force many clean-ups
    options.restart_unit = 4;
    for (std::uint64_t seed = 0; seed < 25; ++seed) {
        const Cnf cnf = random_3sat(70, 298, seed);
        Solver solver(cnf, options);
        const Result got = solver.solve();
        const DpllResult expected = solve_dpll(cnf, 5'000'000);
        ASSERT_NE(expected.result, Result::Unknown);
        ASSERT_EQ(got, expected.result) << seed;
        if (got == Result::Sat) {
            ASSERT_TRUE(satisfies(solver, cnf));
        }
    }
}
INSTANTIATE_TEST_SUITE_P(Ablations, SolverSettings,
                         ::testing::Values(Setting{"All", true, true, true},
                                           Setting{"NoRestarts", false, true, true},
                                           Setting{"NoDeletion", true, false, true},
                                           Setting{"NoMinimise", true, true, false}),
                         [](const auto& test) { return test.param.name; });

TEST(Solver, StopsAtTheConflictLimit) {
    SolverOptions options;
    options.max_conflicts = 50;
    Solver solver(pigeonhole(9), options);
    EXPECT_EQ(solver.solve(), Result::Unknown);
    EXPECT_LE(solver.stats().conflicts, 50U);
}

TEST(Solver, StopsWhenAsked) {
    std::stop_source source;
    source.request_stop();
    SolverOptions options;
    options.stop = source.get_token();
    Solver solver(pigeonhole(9), options);
    EXPECT_EQ(solver.solve(), Result::Unknown);
}

TEST(Dimacs, ReadsCommentsAndClausesOverSeveralLines) {
    const Cnf cnf = parse_dimacs("c hello\np cnf 3 2\n1 -2\n3 0\n-1 0\n");
    EXPECT_EQ(cnf.vars, 3U);
    ASSERT_EQ(cnf.clauses.size(), 2U);
    EXPECT_EQ(cnf.clauses[0], (Clause{Lit(0), Lit(1, true), Lit(2)}));
}

TEST(Dimacs, RejectsBrokenFiles) {
    EXPECT_THROW((void)parse_dimacs("1 2 0\n"), std::invalid_argument);
    EXPECT_THROW((void)parse_dimacs("p cnf 2 1\n1 3 0\n"), std::invalid_argument);
    EXPECT_THROW((void)parse_dimacs("p cnf 2 2\n1 2 0\n"), std::invalid_argument);
    EXPECT_THROW((void)parse_dimacs("p cnf 2 1\n1 2\n"), std::invalid_argument);
    EXPECT_THROW((void)parse_dimacs("p cnf 2 1\n1 x 0\n"), std::invalid_argument);
}

}  // namespace
}  // namespace buildbook
