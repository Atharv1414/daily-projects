#pragma once
// Seeded rulebooks and orders of realistic size, with known faults planted in them.

#include <cstdint>
#include <vector>

#include "buildbook/rulebook.hpp"

namespace buildbook {

struct GeneratorOptions {
    std::uint64_t seed = 7;
    std::size_t families = 60;
    std::size_t rules = 1500;
    std::size_t planted_dead = 8;
    std::size_t planted_redundant = 40;
};

struct GeneratedBook {
    Rulebook book;
    std::vector<OptionId> dead;      // options made impossible on purpose
    std::vector<RuleId> redundant;   // rules added although others already imply them
    std::vector<Selection> anchors;  // vehicles every rule was checked against
};

[[nodiscard]] GeneratedBook generate_book(const GeneratorOptions& options);

// Orders made by changing a few choices of buildable vehicles, so some are wrong in the way real
// orders are wrong.
[[nodiscard]] std::vector<Selection> generate_orders(const Rulebook& book,
                                                     const std::vector<Selection>& anchors,
                                                     std::size_t count, std::uint64_t seed);

}  // namespace buildbook
