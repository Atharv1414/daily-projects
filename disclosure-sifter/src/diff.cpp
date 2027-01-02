#include "disclosure/diff.hpp"

#include <algorithm>
#include <span>

namespace disclosure {
namespace {

using Words = std::span<const std::string>;

void append(std::vector<DiffRun>& runs, Change change, const std::string& word) {
    if (runs.empty() || runs.back().change != change) runs.push_back({change, {}});
    runs.back().words.push_back(word);
}

/// The edits for the part that differs. Empty result when more than `max_edits` are needed.
std::vector<Change> shortest_edit(Words a, Words b, std::size_t max_edits) {
    const auto n = std::ssize(a);
    const auto m = std::ssize(b);
    const auto limit = std::min<std::ptrdiff_t>(n + m, static_cast<std::ptrdiff_t>(max_edits));
    // furthest[k + limit + 1] is the furthest position in `a` reached on diagonal k.
    std::vector<std::ptrdiff_t> furthest(static_cast<std::size_t>(2 * limit + 3), 0);
    const auto at = [&](std::ptrdiff_t k) { return static_cast<std::size_t>(k + limit + 1); };
    std::vector<std::vector<std::ptrdiff_t>> history;
    std::ptrdiff_t needed = -1;
    for (std::ptrdiff_t d = 0; d <= limit && needed < 0; ++d) {
        // Only diagonals -d..d can have been touched, so only those are remembered.
        history.emplace_back(furthest.begin() + static_cast<std::ptrdiff_t>(at(-d)) - 1,
                             furthest.begin() + static_cast<std::ptrdiff_t>(at(d)) + 2);
        for (std::ptrdiff_t k = -d; k <= d; k += 2) {
            const bool down = k == -d || (k != d && furthest[at(k - 1)] < furthest[at(k + 1)]);
            auto x = down ? furthest[at(k + 1)] : furthest[at(k - 1)] + 1;
            while (x < n && x - k < m &&
                   a[static_cast<std::size_t>(x)] == b[static_cast<std::size_t>(x - k)]) {
                ++x;
            }
            furthest[at(k)] = x;
            if (x >= n && x - k >= m) {
                needed = d;
                break;
            }
        }
    }
    std::vector<Change> edits;
    if (needed < 0) return edits;
    auto x = n;
    auto y = m;
    for (auto d = needed; d > 0; --d) {
        const auto& before = history[static_cast<std::size_t>(d)];
        const auto then = [&](std::ptrdiff_t k) {
            return before[static_cast<std::size_t>(k + d + 1)];
        };
        const auto k = x - y;
        const bool down = k == -d || (k != d && then(k - 1) < then(k + 1));
        const auto from_k = down ? k + 1 : k - 1;
        const auto from_x = then(from_k);
        const auto from_y = from_x - from_k;
        while (x > from_x && y > from_y) {
            edits.push_back(Change::kKeep);
            --x;
            --y;
        }
        edits.push_back(down ? Change::kAdd : Change::kRemove);
        x = from_x;
        y = from_y;
    }
    for (; x > 0; --x) edits.push_back(Change::kKeep);
    std::ranges::reverse(edits);
    return edits;
}

}  // namespace

std::vector<DiffRun> diff_words(const std::vector<std::string>& before,
                                const std::vector<std::string>& after, std::size_t max_edits) {
    Words a{before};
    Words b{after};
    std::size_t head = 0;
    while (head < a.size() && head < b.size() && a[head] == b[head]) ++head;
    std::size_t tail = 0;
    while (tail < a.size() - head && tail < b.size() - head &&
           a[a.size() - 1 - tail] == b[b.size() - 1 - tail]) {
        ++tail;
    }
    std::vector<DiffRun> runs;
    for (const auto& word : a.first(head)) append(runs, Change::kKeep, word);
    const auto mid_a = a.subspan(head, a.size() - head - tail);
    const auto mid_b = b.subspan(head, b.size() - head - tail);
    const auto edits = shortest_edit(mid_a, mid_b, max_edits);
    if (edits.empty()) {
        for (const auto& word : mid_a) append(runs, Change::kRemove, word);
        for (const auto& word : mid_b) append(runs, Change::kAdd, word);
    }
    std::size_t i = 0;
    std::size_t j = 0;
    for (const auto edit : edits) {
        append(runs, edit, edit == Change::kAdd ? mid_b[j] : mid_a[i]);
        if (edit != Change::kAdd) ++i;
        if (edit != Change::kRemove) ++j;
    }
    for (const auto& word : a.last(tail)) append(runs, Change::kKeep, word);
    return runs;
}

std::string render_diff(const std::vector<DiffRun>& runs, std::size_t context) {
    std::string out;
    const auto add = [&](const std::string& word) {
        if (!out.empty() && !out.ends_with("[-") && !out.ends_with("{+")) out += ' ';
        out += word;
    };
    for (std::size_t r = 0; r < runs.size(); ++r) {
        const auto& [change, run] = runs[r];
        if (change == Change::kKeep) {
            const auto before = r == 0 ? 0 : context;  // words kept after the previous change
            const auto after = r + 1 == runs.size() ? 0 : context;
            for (std::size_t i = 0; i < run.size(); ++i) {
                if (i < before || i + after >= run.size()) {
                    add(run[i]);
                } else if (i == before) {
                    add("...");
                }
            }
            continue;
        }
        if (!out.empty()) out += ' ';
        out += change == Change::kRemove ? "[-" : "{+";
        for (const auto& word : run) add(word);
        out += change == Change::kRemove ? "-]" : "+}";
    }
    return out;
}

}  // namespace disclosure
