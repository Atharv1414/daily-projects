#include "rt/chain.hpp"

#include <algorithm>
#include <cstddef>
#include <limits>
#include <vector>

namespace rt {
namespace {

/// Enough to cover a cloned chip plus strays; more than this at one mat is noise, and the
/// earliest few are the ones that could belong to the runner.
constexpr std::size_t kMaxCandidatesPerMat = 5;

struct Search {
    const Course* course;
    const std::vector<std::vector<Split>>* candidates;
    Chain best;
    bool found = false;

    [[nodiscard]] bool better(const Chain& chain) const {
        if (!found) {
            return true;
        }
        if (chain.used != best.used) {
            return chain.used > best.used;
        }
        if (chain.implausible != best.implausible) {
            return chain.implausible < best.implausible;
        }
        if (chain.reads != best.reads) {
            return chain.reads > best.reads;
        }
        return chain.span < best.span;
    }

    /// `last` is the index of the previously chosen mat, -1 before anything is chosen.
    void walk(std::size_t index, int last, Chain& chain) {
        if (index == candidates->size()) {
            if (better(chain)) {
                best = chain;
                found = true;
            }
            return;
        }

        const std::size_t options = std::min((*candidates)[index].size(), kMaxCandidatesPerMat);
        for (std::size_t option = 0; option < options; ++option) {
            const Split& split = (*candidates)[index][option];
            if (last >= 0) {
                const Split& previous = (*candidates)[static_cast<std::size_t>(
                    last)][static_cast<std::size_t>(chain.chosen[static_cast<std::size_t>(last)])];
                if (split.time_of_day <= previous.time_of_day) {
                    continue;  // A runner cannot reach a later mat earlier.
                }
            }

            chain.chosen[index] = static_cast<int>(option);
            ++chain.used;
            chain.reads += split.reads;
            std::size_t added_implausible = 0;
            if (last >= 0) {
                const std::size_t previous_index = static_cast<std::size_t>(last);
                const Split& previous =
                    (*candidates)[previous_index]
                                 [static_cast<std::size_t>(chain.chosen[previous_index])];
                const double metres =
                    course->mats[index].metres - course->mats[previous_index].metres;
                const double seconds =
                    static_cast<double>(split.time_of_day - previous.time_of_day) /
                    static_cast<double>(kMillisPerSecond);
                if (seconds > 0.0 && metres > 0.0 &&
                    metres / seconds > course->fastest_metres_per_second) {
                    added_implausible = 1;
                }
            }
            chain.implausible += added_implausible;

            const Millis previous_span = chain.span;
            if (last >= 0) {
                const std::size_t first = first_chosen(chain);
                const Split& opening =
                    (*candidates)[first][static_cast<std::size_t>(chain.chosen[first])];
                chain.span = split.time_of_day - opening.time_of_day;
            }

            walk(index + 1, static_cast<int>(index), chain);

            chain.span = previous_span;
            chain.implausible -= added_implausible;
            chain.reads -= split.reads;
            --chain.used;
            chain.chosen[index] = -1;
        }

        // Skipping this mat is always allowed: mats miss chips.
        walk(index + 1, last, chain);
    }

    [[nodiscard]] static std::size_t first_chosen(const Chain& chain) {
        for (std::size_t index = 0; index < chain.chosen.size(); ++index) {
            if (chain.chosen[index] >= 0) {
                return index;
            }
        }
        return 0;
    }
};

}  // namespace

Chain choose_chain(const Course& course, const std::vector<std::vector<Split>>& candidates) {
    Chain chain;
    chain.chosen.assign(candidates.size(), -1);
    if (candidates.empty() || course.mats.size() != candidates.size()) {
        return chain;
    }

    // The common case by far: at most one crossing at every mat, and nothing to decide. The
    // full search would give the same answer, and this keeps a field of twelve thousand off it.
    const bool simple = std::all_of(candidates.begin(), candidates.end(),
                                    [](const std::vector<Split>& mat) { return mat.size() <= 1; });
    if (simple) {
        Chain only;
        only.chosen.assign(candidates.size(), -1);
        const Split* previous = nullptr;
        std::size_t previous_index = 0;
        Millis first = 0;
        bool ordered = true;
        for (std::size_t index = 0; index < candidates.size(); ++index) {
            if (candidates[index].empty()) {
                continue;
            }
            const Split& split = candidates[index].front();
            if (previous != nullptr && split.time_of_day <= previous->time_of_day) {
                ordered = false;  // Out of order even with nothing to choose: use the search.
                break;
            }
            only.chosen[index] = 0;
            only.reads += split.reads;
            if (only.used == 0) {
                first = split.time_of_day;
            }
            ++only.used;
            only.span = split.time_of_day - first;
            if (previous != nullptr) {
                const double metres =
                    course.mats[index].metres - course.mats[previous_index].metres;
                const double seconds =
                    static_cast<double>(split.time_of_day - previous->time_of_day) /
                    static_cast<double>(kMillisPerSecond);
                if (seconds > 0.0 && metres > 0.0 &&
                    metres / seconds > course.fastest_metres_per_second) {
                    ++only.implausible;
                }
            }
            previous = &split;
            previous_index = index;
        }
        if (ordered) {
            return only;
        }
    }

    Search search{&course, &candidates, {}, false};
    search.best.chosen.assign(candidates.size(), -1);
    Chain working;
    working.chosen.assign(candidates.size(), -1);
    search.walk(0, -1, working);
    return search.found ? search.best : chain;
}

}  // namespace rt
