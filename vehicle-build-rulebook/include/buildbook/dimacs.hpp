#pragma once
// The standard text format for SAT problems, two standard problem families, and the textbook
// search that CDCL is measured against.

#include <cstdint>
#include <optional>
#include <string_view>

#include "buildbook/literal.hpp"
#include "buildbook/solver.hpp"

namespace buildbook {

[[nodiscard]] Cnf parse_dimacs(std::string_view text);  // throws std::invalid_argument

[[nodiscard]] Cnf random_3sat(std::uint32_t vars, std::size_t clauses, std::uint64_t seed);
// `holes + 1` pigeons into `holes` holes: impossible, and hard for any solver of this kind.
[[nodiscard]] Cnf pigeonhole(std::uint32_t holes);

struct DpllResult {
    Result result = Result::Unknown;
    std::uint64_t decisions = 0;
};
// Backtracking with unit propagation but no learning.
[[nodiscard]] DpllResult solve_dpll(const Cnf& cnf, std::uint64_t max_decisions);

}  // namespace buildbook
