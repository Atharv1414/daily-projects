#include "buildbook/proof.hpp"

#include <gtest/gtest.h>

#include "buildbook/dimacs.hpp"
#include "buildbook/solver.hpp"

namespace buildbook {
namespace {

struct Logged {
    Result result;
    ProofLog log;
};

Logged solve_logged(const Cnf& cnf, SolverOptions options = {}) {
    Logged run{Result::Unknown, {}};
    Solver solver(options);
    solver.log_proof_to(&run.log);
    solver.reserve_vars(cnf.vars);
    for (const Clause& c : cnf.clauses) solver.add_clause(c);
    run.result = solver.solve();
    return run;
}

TEST(Proof, EveryImpossibleRandomFormulaIsConfirmed) {
    int confirmed = 0;
    for (std::uint64_t seed = 0; seed < 60; ++seed) {
        const Cnf cnf = random_3sat(50, 240, seed);
        const Logged run = solve_logged(cnf);
        if (run.result != Result::Unsat) continue;
        const ProofVerdict verdict = check_proof(cnf, run.log, {});
        ASSERT_TRUE(verdict.valid) << verdict.problem;
        ++confirmed;
    }
    EXPECT_GT(confirmed, 30);
}

TEST(Proof, StillHoldsWhenClausesAreDeletedAlongTheWay) {
    SolverOptions options;
    options.first_reduce = 60;
    const Cnf cnf = pigeonhole(6);
    const Logged run = solve_logged(cnf, options);
    ASSERT_EQ(run.result, Result::Unsat);
    EXPECT_NE(run.log.to_drat().find("d "), std::string::npos);
    EXPECT_TRUE(check_proof(cnf, run.log, {}).valid);
}

TEST(Proof, AForgedStepIsRejected) {
    Cnf cnf;
    cnf.vars = 3;
    cnf.add({Lit(0), Lit(1)});
    ProofLog log;
    log.learn({Lit(2)});  // nothing says so
    const ProofVerdict verdict = check_proof(cnf, log, {});
    EXPECT_FALSE(verdict.valid);
    EXPECT_NE(verdict.problem.find("does not follow"), std::string::npos);
}

TEST(Proof, AProofOfOneFormulaDoesNotServeAnother) {
    const Cnf impossible = pigeonhole(4);
    const Logged run = solve_logged(impossible);
    Cnf weaker = impossible;
    weaker.clauses.erase(weaker.clauses.begin());  // one pigeon no longer needs a hole
    EXPECT_TRUE(check_proof(impossible, run.log, {}).valid);
    EXPECT_FALSE(check_proof(weaker, run.log, {}).valid);
}

TEST(Proof, AnEmptyProofOnlyWorksForTheObvious) {
    Cnf cnf;
    cnf.vars = 2;
    cnf.add({Lit(0)});
    cnf.add({~Lit(0), Lit(1)});
    EXPECT_TRUE(check_proof(cnf, {}, {Lit(1)}).valid);
    EXPECT_FALSE(check_proof(cnf, {}, {~Lit(1)}).valid);
    EXPECT_FALSE(check_proof(pigeonhole(3), {}, {}).valid);
}

TEST(Proof, WritesTheStandardFormat) {
    ProofLog log;
    log.learn({Lit(0), ~Lit(2)});
    log.forget({Lit(1)});
    log.learn({});
    EXPECT_EQ(log.to_drat(), "1 -3 0\nd 2 0\n0\n");
}

}  // namespace
}  // namespace buildbook
