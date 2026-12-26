#pragma once
// Turns a rulebook into clauses.
//
// Every rule gets one literal that is true exactly when the rule holds. That single decision gives
// all the questions their shape: assume the literal to enforce the rule, leave it alone to drop the
// rule, or assume its opposite to look for a vehicle that breaks it.

#include <cstdint>
#include <map>
#include <span>
#include <utility>
#include <vector>

#include "buildbook/literal.hpp"
#include "buildbook/rulebook.hpp"

namespace buildbook {

class Encoder {
  public:
    // Diagram: a mass limit is spelt out in clauses. Symbolic: it is a bare variable whose meaning
    // the caller supplies, and every helper is exact. The counter needs both.
    enum class MassLimits { Diagram, Symbolic };

    // Option i becomes variable i. The one-or-none limits on families are always enforced.
    explicit Encoder(const Rulebook& book, MassLimits mode = MassLimits::Diagram);

    // Exact: the literal is true exactly when the condition holds. Implied: the literal being true
    // makes the condition hold, and nothing is promised otherwise. That is enough wherever the
    // literal is only ever asked for, and it leaves the solver far less to work out.
    enum class Meaning { Exact, Implied };

    [[nodiscard]] Lit define(const Expr& e, Meaning meaning = Meaning::Exact);
    // Makes the condition compulsory, with direct clauses where its shape allows.
    void require(const Expr& e);

    // At most `limit` of the inputs are true.
    [[nodiscard]] Lit at_most(std::span<const Lit> inputs, std::int64_t limit,
                              Meaning meaning = Meaning::Exact);

    // The distinct mass limits met so far, lowest first.
    [[nodiscard]] std::vector<std::pair<std::int64_t, Lit>> mass_limits() const {
        return {mass_limits_.begin(), mass_limits_.end()};
    }

    [[nodiscard]] static Lit option(OptionId id) { return Lit(id); }
    [[nodiscard]] const Cnf& cnf() const { return cnf_; }
    [[nodiscard]] Cnf& cnf() { return cnf_; }

  private:
    // One decision in a weighted sum: pick one branch, or none of them for `skip`.
    struct Layer {
        std::vector<Lit> picks;
        std::vector<std::int64_t> weights;
        bool may_skip = true;
    };
    // A node of the decision diagram for "the layers from here on add up to at most the budget",
    // with the range of budgets that give the very same function.
    struct Node {
        Lit lit;
        std::int64_t low;
        std::int64_t high;
    };
    [[nodiscard]] Lit sum_at_most(const std::vector<Layer>& layers, std::int64_t limit,
                                  Meaning meaning);
    [[nodiscard]] Lit constant(bool value);
    [[nodiscard]] Lit all_of(std::vector<Lit> parts);
    [[nodiscard]] Lit any_of(std::vector<Lit> parts);

    const Rulebook& book_;
    MassLimits mode_;
    Cnf cnf_;
    Lit true_;
    std::map<std::int64_t, Lit> mass_limits_;
    std::map<std::int64_t, Lit> implied_mass_limits_;
};

}  // namespace buildbook
