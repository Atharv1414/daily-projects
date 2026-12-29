#pragma once

#include <cstddef>
#include <vector>

#include "rt/model.hpp"

namespace rt {

/// Which crossing at each mat belongs to this runner's own race.
struct Chain {
    /// One entry per mat, in course order: the index of the chosen crossing, or -1 for none.
    std::vector<int> chosen;
    /// How many mats the chain uses.
    std::size_t used = 0;
    /// Segments covered faster than anyone can run. Kept, not forbidden: a chain that has to
    /// contain one is evidence about the runner, and hiding it would hide a cut course.
    std::size_t implausible = 0;
    /// Raw reads behind the chosen crossings. A runner crossing a mat is read many times by
    /// several antennas; a chip in a passing bag is read once, weakly. Preferring the
    /// better-read crossing is what keeps a stray read from becoming somebody's start time.
    std::size_t reads = 0;
    /// First to last chosen crossing.
    Millis span = 0;
};

/// Picks the crossings that make up one runner's race.
///
/// A chip can be read where its owner never ran: chips travel in bags past gantries, a spectator
/// turns up in last year's number, and a cloned number is on the course twice. Taking the
/// earliest read at each mat — the obvious rule — then gives split times that go backwards and a
/// finish before the start, and every such runner lands on a timekeeper's desk.
///
/// Instead every combination of crossings is considered and the most plausible one chosen: the
/// chain that uses the most timing points, then has the fewest impossible segments, then rests
/// on the most reads, then is the tightest in time. With at most a handful of candidates at six
/// mats the whole space is small enough to enumerate, so the answer is the best one and not a
/// greedy guess at it.
///
/// `candidates` holds the crossings seen at each mat, in course order.
[[nodiscard]] Chain choose_chain(const Course& course,
                                 const std::vector<std::vector<Split>>& candidates);

}  // namespace rt
