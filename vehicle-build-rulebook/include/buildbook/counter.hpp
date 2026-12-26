#pragma once
// Exact counting: how many different vehicles can be built, and how heavy are they?

#include <cstdint>
#include <optional>
#include <span>
#include <vector>

#include "buildbook/literal.hpp"
#include "buildbook/rulebook.hpp"

namespace buildbook {

// histogram[m] is how many solutions weigh m in total. Trailing zeros are never stored, so an empty
// histogram means no solutions.
using Histogram = std::vector<std::uint64_t>;

struct CountOptions {
    bool components = true;  // split into parts that share no variable
    bool cache = true;       // remember parts already counted
    std::uint64_t max_decisions = 20'000'000;
};

struct CountResult {
    std::optional<Histogram> histogram;  // nothing if the decision limit was reached
    std::uint64_t decisions = 0;
    std::uint64_t cache_hits = 0;

    [[nodiscard]] std::uint64_t total() const;
};

// Counts assignments that satisfy the formula, by the total weight of the variables that are true.
// Throws std::overflow_error rather than return a count that has wrapped around.
[[nodiscard]] CountResult count_models(const Cnf& cnf, std::span<const std::int64_t> weights = {},
                                       const CountOptions& options = {});

// Every vehicle the rules in force on the date allow, by mass of options in kilograms.
[[nodiscard]] CountResult count_vehicles(const Rulebook& book, Date date,
                                         const CountOptions& options = {});

}  // namespace buildbook
