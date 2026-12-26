#pragma once
// Conflict-driven clause learning (CDCL) SAT solver, incremental under assumptions.

#include <cstdint>
#include <optional>
#include <span>
#include <stop_token>
#include <vector>

#include "buildbook/literal.hpp"

namespace buildbook {

class ProofLog;

enum class Result { Sat, Unsat, Unknown };

struct SolverOptions {
    bool restarts = true;
    bool delete_learnts = true;
    bool minimise = true;
    double activity_decay = 0.95;
    std::uint32_t restart_unit = 64;             // conflicts in the shortest Luby run
    std::uint32_t first_reduce = 2000;           // learnt clauses kept before the first clean-up
    std::optional<std::uint64_t> max_conflicts;  // per solve() call; Unknown when used up
    std::stop_token stop;
};

struct SolverStats {
    std::uint64_t solves = 0;
    std::uint64_t decisions = 0;
    std::uint64_t propagations = 0;
    std::uint64_t conflicts = 0;
    std::uint64_t restarts = 0;
    std::uint64_t learnt = 0;
    std::uint64_t learnt_literals = 0;
    std::uint64_t literals_minimised = 0;
    std::uint64_t deleted = 0;
};

class Solver {
  public:
    explicit Solver(SolverOptions options = {});
    explicit Solver(const Cnf& cnf, SolverOptions options = {});

    Var new_var();
    void reserve_vars(std::uint32_t count);
    // Adds a clause. Returns false once the formula is unsatisfiable whatever is assumed.
    bool add_clause(std::span<const Lit> literals);

    // Is there an assignment that satisfies every clause and every assumption?
    [[nodiscard]] Result solve(std::span<const Lit> assumptions = {});

    // After Sat: a complete assignment.
    [[nodiscard]] bool model(Var v) const { return model_[v] == Value::True; }
    [[nodiscard]] bool model(Lit l) const { return model(l.var()) != l.negated(); }
    // After Unsat: a subset of the assumptions that cannot all hold. Empty if none are needed.
    [[nodiscard]] const std::vector<Lit>& core() const { return core_; }

    [[nodiscard]] std::uint32_t var_count() const {
        return static_cast<std::uint32_t>(assign_.size());
    }
    [[nodiscard]] const SolverStats& stats() const { return stats_; }

    // Records every learnt clause so that a separate checker can confirm Unsat answers.
    void log_proof_to(ProofLog* log) { proof_ = log; }
    // Leaves a variable out of the search. Only for variables that the others settle, or that are
    // harmless when false: an unset one reads as false in the model.
    void never_decide(Var v) { decidable_[v] = 0; }
    // Which way a decision on this variable goes first (later choices are remembered).
    void prefer(Var v, bool value) { phase_[v] = value ? 1 : 0; }

  private:
    using ClauseRef = std::uint32_t;
    static constexpr ClauseRef kNoClause = 0xFFFFFFFFU;

    struct Header {
        std::uint32_t start = 0;
        std::uint32_t size = 0;
        std::uint32_t lbd = 0;  // decision levels in the clause when learnt: fewer is better
        float activity = 0.0F;
        bool learnt = false;
        bool live = false;
    };
    struct Watch {
        ClauseRef clause;
        Lit blocker;  // if this is true the clause need not be opened
    };

    [[nodiscard]] Value value(Lit l) const {
        const Value v = assign_[l.var()];
        if (v == Value::Unset) return v;
        return (v == Value::True) != l.negated() ? Value::True : Value::False;
    }
    [[nodiscard]] std::uint32_t level() const {
        return static_cast<std::uint32_t>(level_starts_.size());
    }

    ClauseRef store(std::span<const Lit> literals, bool learnt, std::uint32_t lbd);
    void attach(ClauseRef ref);
    void enqueue(Lit l, ClauseRef reason);
    [[nodiscard]] ClauseRef propagate();
    void backtrack(std::uint32_t target);
    std::uint32_t analyse(ClauseRef conflict);  // fills learnt_, returns the backjump level
    [[nodiscard]] bool redundant(Lit l);
    void analyse_final(Lit failed);
    void reduce_learnts();
    void compact();
    [[nodiscard]] std::optional<Lit> pick_branch();
    [[nodiscard]] std::uint32_t count_levels(std::span<const Lit> literals);

    void bump_var(Var v);
    void bump_clause(Header& h);

    // Binary max-heap of unassigned variables, ordered by activity.
    void heap_insert(Var v);
    [[nodiscard]] Var heap_pop();
    void heap_up(std::size_t i);
    void heap_down(std::size_t i);

    SolverOptions options_;
    SolverStats stats_;
    ProofLog* proof_ = nullptr;
    bool consistent_ = true;

    std::vector<Lit> arena_;  // all clause literals, end to end
    std::vector<Header> clauses_;
    std::vector<ClauseRef> free_headers_;
    std::vector<ClauseRef> learnts_;
    std::size_t dead_literals_ = 0;
    std::vector<std::vector<Watch>> watches_;  // indexed by the literal that became true

    std::vector<Value> assign_;
    std::vector<std::uint32_t> level_of_;
    std::vector<ClauseRef> reason_;
    std::vector<std::uint8_t> phase_;
    std::vector<std::uint8_t> decidable_;
    std::vector<double> activity_;
    std::vector<Lit> trail_;
    std::vector<std::size_t> level_starts_;
    std::size_t queue_head_ = 0;

    std::vector<Var> heap_;
    std::vector<std::int64_t> heap_index_;
    double var_step_ = 1.0;
    float clause_step_ = 1.0F;
    std::uint64_t next_reduce_ = 0;

    std::vector<std::uint8_t> seen_;
    std::vector<Var> to_clear_;
    std::vector<Lit> stack_;
    std::vector<Lit> learnt_;
    std::vector<std::uint64_t> level_stamp_;
    std::uint64_t stamp_ = 0;

    std::vector<Value> model_;
    std::vector<Lit> core_;
};

// 1, 1, 2, 1, 1, 2, 4, ... : the restart schedule, from index 0.
[[nodiscard]] std::uint64_t luby(std::uint64_t index);

}  // namespace buildbook
