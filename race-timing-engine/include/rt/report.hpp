#pragma once

#include <cstddef>
#include <string>
#include <vector>

#include "rt/integrity.hpp"
#include "rt/leaderboard.hpp"
#include "rt/model.hpp"
#include "rt/results.hpp"

namespace rt {

[[nodiscard]] std::string render_results(const std::vector<Leaderboard::Placing>& placings,
                                         std::size_t limit);

[[nodiscard]] std::string render_splits(const Course& course, const Entrant& entrant,
                                        const Result& result);

[[nodiscard]] std::string render_totals(const ResultTotals& totals);

[[nodiscard]] std::string render_findings(const std::vector<Finding>& findings, std::size_t limit);

[[nodiscard]] std::string render_team_scores(const std::vector<Leaderboard::TeamScore>& scores,
                                             std::size_t limit);

}  // namespace rt
