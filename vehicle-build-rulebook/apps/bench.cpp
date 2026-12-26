// Timings for the README. Everything is seeded, so only the clock differs between runs.

#include "bench.hpp"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <functional>
#include <string>
#include <vector>

#include "buildbook/analysis.hpp"
#include "buildbook/dimacs.hpp"
#include "buildbook/generator.hpp"

namespace {

using namespace buildbook;
using Clock = std::chrono::steady_clock;

const Date kToday{std::chrono::year(2027), std::chrono::January, std::chrono::day(15)};

double milliseconds(const std::function<void()>& work) {
    const auto start = Clock::now();
    work();
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

double percentile(std::vector<double> values, double p) {
    std::ranges::sort(values);
    return values[static_cast<std::size_t>(p * static_cast<double>(values.size() - 1))];
}

void bench_rulebook() {
    std::puts("== A generated rulebook ==");
    const GeneratedBook g = generate_book({});
    std::unique_ptr<Analyser> analyser;
    const double build =
        milliseconds([&] { analyser = std::make_unique<Analyser>(g.book, kToday); });
    std::printf("%zu families, %zu options, %zu rules -> %u variables, %zu clauses in %.1f ms\n",
                g.book.families.size(), g.book.options.size(), g.book.rules.size(),
                analyser->strict_cnf().vars, analyser->strict_cnf().clauses.size(), build);

    Health h;
    const double health = milliseconds([&] { h = analyser->health(); });
    std::size_t dead_found = 0;
    for (const OptionId id : g.dead) {
        dead_found +=
            std::ranges::any_of(h.dead, [&](const DeadOption& d) { return d.option == id; }) ? 1U
                                                                                             : 0U;
    }
    std::size_t redundant_found = 0;
    for (const RuleId id : g.redundant) {
        redundant_found +=
            std::ranges::any_of(h.redundant, [&](const RedundantRule& r) { return r.rule == id; })
                ? 1U
                : 0U;
    }
    std::printf("full health check %.0f ms: %zu of %zu planted dead options (%zu reported), ",
                health, dead_found, g.dead.size(), h.dead.size());
    std::printf("%zu of %zu planted redundant rules (%zu reported)\n", redundant_found,
                g.redundant.size(), h.redundant.size());
    std::size_t proved = 0;
    const double proving = milliseconds([&] {
        for (const DeadOption& d : h.dead) proved += analyser->certify(d.why).valid ? 1U : 0U;
    });
    std::printf("proofs confirmed %zu of %zu in %.0f ms\n", proved, h.dead.size(), proving);

    std::vector<double> guide_ms;
    for (std::size_t i = 0; i < 100; ++i) {
        const std::vector<OptionId> all = g.anchors[i % g.anchors.size()].ids();
        const std::vector<OptionId> some(all.begin(),
                                         all.begin() + static_cast<std::ptrdiff_t>(i % 12));
        guide_ms.push_back(milliseconds([&] { (void)analyser->guide(some); }));
    }
    std::printf("status of all %zu options after a pick: median %.2f ms, 95th percentile %.2f ms\n",
                g.book.options.size(), percentile(guide_ms, 0.5), percentile(guide_ms, 0.95));

    const std::vector<Selection> orders = generate_orders(g.book, g.anchors, 100'000, 11);
    std::vector<const Selection*> bad;
    const double replay = milliseconds([&] {
        for (const Selection& s : orders) {
            if (!broken_families(g.book, s).empty() ||
                !broken_rules(g.book, s, analyser->rules()).empty()) {
                bad.push_back(&s);
            }
        }
    });
    std::printf("replay of 100,000 orders: %.0f ms, %.1f%% not buildable\n", replay,
                static_cast<double>(bad.size()) / 1000.0);
    std::vector<double> why_ms;
    std::vector<double> fix_ms;
    std::size_t changes = 0;
    const std::size_t sample = std::min<std::size_t>(bad.size(), 200);
    for (std::size_t i = 0; i < sample; ++i) {
        const std::vector<OptionId> ids = bad[i]->ids();
        why_ms.push_back(milliseconds([&] { (void)analyser->why_impossible(ids); }));
        std::optional<Repair> fix;
        fix_ms.push_back(milliseconds([&] { fix = analyser->repair(*bad[i]); }));
        changes += fix ? fix->changes.size() : 0;
    }
    std::printf("minimal reason: median %.2f ms, 95th %.2f ms\n", percentile(why_ms, 0.5),
                percentile(why_ms, 0.95));
    std::printf("fewest-changes repair: median %.1f ms, 95th %.1f ms, %.2f changes on average\n",
                percentile(fix_ms, 0.5), percentile(fix_ms, 0.95),
                static_cast<double>(changes) / static_cast<double>(sample));
}

void bench_solver() {
    std::puts("\n== The solver on standard problems ==");
    std::puts("random 3-SAT at the hardest ratio (4.26 clauses a variable), 20 problems each");
    constexpr std::uint64_t kLimit = 3'000'000;
    for (const std::uint32_t vars : {60U, 100U, 140U, 180U, 220U}) {
        double cdcl = 0.0;
        double dpll = 0.0;
        std::uint64_t conflicts = 0;
        std::uint64_t decisions = 0;
        std::size_t gave_up = 0;
        std::size_t disagreements = 0;
        const bool baseline = vars <= 140;
        for (std::uint64_t seed = 0; seed < 20; ++seed) {
            const Cnf cnf = random_3sat(vars, static_cast<std::size_t>(vars * 4.26), seed);
            Solver solver(cnf);
            Result a = Result::Unknown;
            cdcl += milliseconds([&] { a = solver.solve(); });
            conflicts += solver.stats().conflicts;
            if (!baseline) continue;
            DpllResult b;
            dpll += milliseconds([&] { b = solve_dpll(cnf, kLimit); });
            decisions += b.decisions;
            gave_up += b.result == Result::Unknown ? 1U : 0U;
            disagreements += b.result != Result::Unknown && b.result != a ? 1U : 0U;
        }
        std::printf("  %3u variables: learning %8.2f ms (%6llu conflicts)", vars, cdcl / 20,
                    static_cast<unsigned long long>(conflicts / 20));
        if (baseline) {
            std::printf("   no learning %9.2f ms (%8llu decisions, %zu gave up, %zu disagree)",
                        dpll / 20, static_cast<unsigned long long>(decisions / 20), gave_up,
                        disagreements);
        }
        std::puts("");
    }

    std::puts("what each part is worth: total for 20 random problems of 200 variables");
    const auto ablate = [](const char* name, const SolverOptions& options) {
        std::uint64_t conflicts = 0;
        const double ms = milliseconds([&] {
            for (std::uint64_t seed = 100; seed < 120; ++seed) {
                Solver solver(random_3sat(200, 852, seed), options);
                (void)solver.solve();
                conflicts += solver.stats().conflicts;
            }
        });
        std::printf("  %-24s %7.0f ms, %7llu conflicts\n", name, ms,
                    static_cast<unsigned long long>(conflicts));
    };
    ablate("everything on", {});
    SolverOptions options;
    options.minimise = false;
    ablate("no clause minimisation", options);
    options = {};
    options.restarts = false;
    ablate("no restarts", options);
    options = {};
    options.delete_learnts = false;
    ablate("keep every clause", options);

    std::puts("pigeonhole, proof checked");
    for (const std::uint32_t holes : {6U, 7U, 8U, 9U}) {
        const Cnf cnf = pigeonhole(holes);
        ProofLog log;
        Solver solver;
        solver.log_proof_to(&log);
        solver.reserve_vars(cnf.vars);
        for (const Clause& c : cnf.clauses) solver.add_clause(c);
        const double solve = milliseconds([&] { (void)solver.solve(); });
        ProofVerdict verdict;
        const double check = milliseconds([&] { verdict = check_proof(cnf, log, {}); });
        std::printf("  %u into %u: solved in %.0f ms, %zu proof steps %s in %.0f ms\n", holes + 1,
                    holes, solve, verdict.checked, verdict.valid ? "confirmed" : "REJECTED", check);
    }
}

}  // namespace

int run_benchmarks() {
    bench_rulebook();
    bench_solver();
    return 0;
}
