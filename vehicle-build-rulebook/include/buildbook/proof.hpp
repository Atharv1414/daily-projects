#pragma once
// Proof logging and an independent checker.
//
// A learnt clause is accepted only if assuming its opposite and propagating units reaches a
// contradiction ("reverse unit propagation"). The checker shares no code with the solver, so a bug
// in clause learning shows up as a rejected proof instead of a wrong answer about a vehicle.

#include <cstdint>
#include <string>
#include <vector>

#include "buildbook/literal.hpp"

namespace buildbook {

class ProofLog {
  public:
    struct Step {
        bool is_delete = false;
        Clause clause;
    };
    void learn(Clause c) { steps_.push_back({false, std::move(c)}); }
    void forget(Clause c) { steps_.push_back({true, std::move(c)}); }
    [[nodiscard]] const std::vector<Step>& steps() const { return steps_; }
    [[nodiscard]] std::vector<Step>& steps() { return steps_; }
    [[nodiscard]] std::string to_drat() const;  // the text format used in SAT competitions

  private:
    std::vector<Step> steps_;
};

struct ProofVerdict {
    bool valid = false;
    std::size_t checked = 0;
    std::string problem;
};

// Confirms that `cnf` implies `claim`. An empty claim means the formula has no solution at all.
[[nodiscard]] ProofVerdict check_proof(const Cnf& cnf, const ProofLog& log, const Clause& claim);

}  // namespace buildbook
