#pragma once

#include <cstddef>
#include <string>
#include <vector>

namespace disclosure {

enum class Change { kKeep, kRemove, kAdd };

/// A run of words that were all kept, all removed or all added.
struct DiffRun {
    Change change = Change::kKeep;
    std::vector<std::string> words;

    friend bool operator==(const DiffRun&, const DiffRun&) = default;
};

/// Shortest word-by-word edit from `before` to `after` (Myers, 1986).
///
/// Past `max_edits` the middle is reported as replaced in one piece: still correct, but no longer
/// the shortest. This bounds memory, which grows with the square of the number of edits.
[[nodiscard]] std::vector<DiffRun> diff_words(const std::vector<std::string>& before,
                                              const std::vector<std::string>& after,
                                              std::size_t max_edits = 2000);

/// "the wall is [-not-] {+now+} safe", with long unchanged stretches shortened.
[[nodiscard]] std::string render_diff(const std::vector<DiffRun>& runs, std::size_t context = 6);

}  // namespace disclosure
