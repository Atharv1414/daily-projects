#pragma once
// Plain-English output for the command line.

#include <ostream>

#include "buildbook/analysis.hpp"

namespace buildbook {

void print_conflict(std::ostream& out, const Rulebook& book, const Conflict& conflict,
                    std::string_view indent);
void print_order(std::ostream& out, Analyser& analyser, const Selection& order);
void print_guide(std::ostream& out, Analyser& analyser, const Selection& picks);
// Returns false if the rulebook has a fault that should stop its release.
bool print_health(std::ostream& out, Analyser& analyser, Date date, bool prove);
void print_changes(std::ostream& out, const Rulebook& book, Date before, Date after);

// 1234567 -> 1,234,567
[[nodiscard]] std::string grouped(std::string digits);

}  // namespace buildbook
