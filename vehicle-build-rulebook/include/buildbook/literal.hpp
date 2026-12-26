#pragma once
// Variables, literals and clauses: the vocabulary shared by the solver, the proof checker and the
// encoder.

#include <compare>
#include <cstdint>
#include <cstdlib>
#include <vector>

namespace buildbook {

using Var = std::uint32_t;

// A variable or its negation, packed as 2v or 2v+1 so it can index an array directly.
class Lit {
  public:
    constexpr Lit() = default;
    constexpr explicit Lit(Var v, bool negated = false) : code_(2 * v + (negated ? 1U : 0U)) {}

    [[nodiscard]] static constexpr Lit from_code(std::uint32_t code) {
        Lit l;
        l.code_ = code;
        return l;
    }
    [[nodiscard]] constexpr Var var() const { return code_ >> 1U; }
    [[nodiscard]] constexpr bool negated() const { return (code_ & 1U) != 0; }
    [[nodiscard]] constexpr std::uint32_t code() const { return code_; }
    [[nodiscard]] constexpr Lit operator~() const { return from_code(code_ ^ 1U); }
    // DIMACS numbering: variables from 1, negation as a minus sign.
    [[nodiscard]] constexpr int dimacs() const {
        const int v = static_cast<int>(var()) + 1;
        return negated() ? -v : v;
    }
    [[nodiscard]] static Lit from_dimacs(int value) {
        return Lit(static_cast<Var>(std::abs(value) - 1), value < 0);
    }
    friend constexpr auto operator<=>(Lit, Lit) = default;

  private:
    std::uint32_t code_ = 0;
};

using Clause = std::vector<Lit>;

enum class Value : std::uint8_t { False = 0, True = 1, Unset = 2 };

// A formula in conjunctive normal form: every clause must hold.
struct Cnf {
    std::uint32_t vars = 0;
    std::vector<Clause> clauses;

    [[nodiscard]] Var new_var() { return vars++; }
    void add(Clause c) { clauses.push_back(std::move(c)); }
};

}  // namespace buildbook
