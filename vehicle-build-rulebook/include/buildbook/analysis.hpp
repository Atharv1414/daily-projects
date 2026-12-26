#pragma once
// The questions people ask of a rulebook: is this order buildable, why not, what is the smallest
// fix, what can still be chosen, which options can never be sold, and what does a change break.

#include <optional>
#include <span>
#include <string>
#include <vector>

#include "buildbook/encoder.hpp"
#include "buildbook/proof.hpp"
#include "buildbook/rulebook.hpp"
#include "buildbook/solver.hpp"

namespace buildbook {

// A set of picks and rules that cannot all hold, with nothing in it that could be left out.
struct Conflict {
    std::vector<OptionId> picked;
    std::vector<OptionId> refused;  // options the vehicle was required not to have
    std::vector<RuleId> rules;
};

enum class Status { Open, Fixed, Blocked };

struct Change {
    FamilyId family = 0;
    std::optional<OptionId> remove;
    std::optional<OptionId> add;
};

struct Repair {
    std::vector<Change> changes;
    Selection build;
};

struct DeadOption {
    OptionId option = 0;
    Conflict why;
};

struct RedundantRule {
    RuleId rule = 0;
    std::vector<RuleId> implied_by;  // empty: the family structure alone is enough
};

struct Health {
    std::optional<Conflict> nothing_buildable;  // set when the rules contradict each other
    std::vector<DeadOption> dead;
    std::vector<OptionId> always_fitted;
    std::vector<RedundantRule> redundant;
};

struct RuleEffect {
    RuleId rule = 0;
    bool starts = true;                // false: the rule stops being in force
    std::optional<Selection> example;  // a vehicle whose answer changes; none if nothing changes
};

class Analyser {
  public:
    Analyser(const Rulebook& book, Date date);
    Analyser(const Analyser&) = delete;
    Analyser& operator=(const Analyser&) = delete;

    [[nodiscard]] const Rulebook& book() const { return book_; }
    [[nodiscard]] const std::vector<RuleId>& rules() const { return active_; }

    // Can these picks be part of a complete vehicle?
    [[nodiscard]] bool possible(std::span<const OptionId> picks);
    // If not, the smallest-by-removal reason. Nothing if they can.
    [[nodiscard]] std::optional<Conflict> why_impossible(std::span<const OptionId> picks,
                                                         std::span<const OptionId> refused = {});
    // For every option: may it still be added, must it be, or is it ruled out? Empty if the picks
    // are already impossible.
    [[nodiscard]] std::vector<Status> guide(std::span<const OptionId> picks);
    // The buildable vehicle with the fewest family choices changed.
    [[nodiscard]] std::optional<Repair> repair(const Selection& order);
    [[nodiscard]] Health health();

    // Solves the conflict again with proof logging and has the independent checker confirm it.
    [[nodiscard]] ProofVerdict certify(const Conflict& conflict) const;

    [[nodiscard]] SolverStats stats() const;
    [[nodiscard]] const Cnf& strict_cnf() const { return strict_.cnf(); }

  private:
    [[nodiscard]] std::vector<Lit> shrink(std::vector<Lit> core);
    [[nodiscard]] std::vector<Lit> literals_of(const Conflict& c) const;

    const Rulebook& book_;
    std::vector<RuleId> active_;
    Encoder strict_;              // rules compulsory: fast answers
    Encoder labelled_;            // each rule behind its own literal: explanations
    std::vector<Lit> rule_lits_;  // parallel to active_
    Solver strict_solver_;
    Solver labelled_solver_;
};

// What happens to the set of buildable vehicles between two dates, rule by rule.
[[nodiscard]] std::vector<RuleEffect> compare_dates(const Rulebook& book, Date before, Date after);

// Dates on which the set of active rules changes, in order.
[[nodiscard]] std::vector<Date> change_dates(const Rulebook& book);

}  // namespace buildbook
