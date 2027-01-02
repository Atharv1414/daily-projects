#include "measure.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <iomanip>
#include <ostream>
#include <set>
#include <thread>
#include <vector>

#include "disclosure/cluster.hpp"
#include "disclosure/generator.hpp"
#include "disclosure/minhash.hpp"
#include "disclosure/parallel.hpp"
#include "disclosure/review.hpp"
#include "disclosure/text.hpp"
#include "disclosure/uk_time.hpp"

namespace disclosure {
namespace {

using Message = PlantedTruth::Message;

template <typename Work>
double seconds(Work&& work) {
    const auto start = std::chrono::steady_clock::now();
    work();
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
}

/// The middle of five runs, which a single busy moment on the machine can't spoil.
template <typename Work>
double typical_seconds(Work&& work) {
    std::vector<double> runs;
    for (int i = 0; i < 5; ++i) runs.push_back(seconds(work));
    std::ranges::sort(runs);
    return runs[2];
}

Message key(const Document& doc) { return {normalise_address(doc.from), doc.sent}; }

void score(std::ostream& out, const char* what, const std::set<Message>& planted,
           const std::set<Message>& found) {
    std::size_t right = 0;
    for (const auto& item : found) right += planted.contains(item) ? 1U : 0U;
    out << "  " << what << ": planted " << planted.size() << ", found " << right << ", wrong "
        << found.size() - right << '\n';
}

void against_truth(std::ostream& out, const GeneratedCorpus& made, const ReviewResult& result) {
    std::set<Message> repeated;
    std::set<Message> altered;
    std::set<Message> missing;
    for (std::size_t i = 0; i < made.documents.size(); ++i) {
        if (result.decisions[i].action == Action::kSkipInLater) {
            repeated.insert(key(made.documents[i]));
        }
    }
    for (const auto& a : result.altered) altered.insert(key(made.documents[a.original]));
    // A quotation shows UK time to the minute, so planted times are brought to the same form.
    for (const auto& m : result.missing) missing.emplace(m.from, m.clock);
    std::set<Message> planted_missing;
    for (const auto& [from, sent] : made.truth.missing) {
        planted_missing.emplace(from, (sent + uk_offset(sent)) / 60 * 60);
    }
    out << "Against what the generator planted\n";
    out << "  copies: planted " << made.truth.copies << ", found "
        << result.count(Action::kSkipCopy) << '\n';
    score(out, "repeated in a later email", made.truth.repeated, repeated);
    score(out, "changed quotations", made.truth.altered, altered);
    score(out, "missing emails", planted_missing, missing);
}

std::vector<Link> every_similar_pair(const TextSet& texts, double threshold, unsigned threads) {
    std::vector<std::vector<Link>> rows(texts.runs.size());
    parallel_for(
        texts.runs.size(), threads,
        [&](std::size_t a) {
            for (auto b = a + 1; b < texts.runs.size(); ++b) {
                const auto similarity = jaccard(texts.runs[a], texts.runs[b]);
                if (similarity >= threshold) {
                    rows[a].push_back(
                        {static_cast<std::uint32_t>(a), static_cast<std::uint32_t>(b), similarity});
                }
            }
        },
        8);
    std::vector<Link> all;
    for (const auto& row : rows) all.insert(all.end(), row.begin(), row.end());
    return all;
}

}  // namespace

void measure(std::ostream& out, std::size_t documents, std::uint64_t seed) {
    const auto cores = std::max(1U, std::thread::hardware_concurrency());
    const auto made = generate_corpus(documents, seed);
    ReviewSettings settings;
    settings.threads = cores;
    const auto result = review(made.documents, settings);

    out << std::fixed << std::setprecision(1) << made.documents.size()
        << " emails: " << result.count(Action::kRead) << " read, "
        << result.count(Action::kReadChanges) << " changes only, "
        << result.count(Action::kSkipCopy) << " copies, " << result.count(Action::kSkipInLater)
        << " repeated later\n\n";
    against_truth(out, made, result);

    const auto parsed = parse_all(made.documents, cores);
    std::vector<DocIndex> remaining;
    for (DocIndex i = 0; i < made.documents.size(); ++i) {
        const auto action = result.decisions[i].action;
        if (action == Action::kRead || action == Action::kReadChanges) remaining.push_back(i);
    }
    const auto texts = collect_texts(parsed, remaining, settings);
    const auto count = texts.runs.size();

    std::vector<Link> truth;
    const auto slow =
        seconds([&] { truth = every_similar_pair(texts, settings.threshold, cores); });
    std::vector<Signature> signatures(count);
    std::vector<std::pair<std::uint32_t, std::uint32_t>> pairs;
    std::size_t caught = 0;
    const auto banding = choose_banding(settings.threshold, settings.catch_target);
    const auto fast = typical_seconds([&] {
        parallel_for(count, cores, [&](std::size_t i) {
            signatures[i] = one_permutation_signature(texts.runs[i]);
        });
        pairs = candidate_pairs(signatures, banding, cores);
        caught = 0;
        for (const auto& [a, b] : pairs) {
            caught += jaccard(texts.runs[a], texts.runs[b]) >= settings.threshold ? 1U : 0U;
        }
    });
    out << "\nFinding similar texts among " << count << " (" << banding.bands << " bands of "
        << banding.rows << ")\n  every pair: " << std::setprecision(2) << slow << " s, "
        << truth.size() << " similar pairs\n  sketches:   " << std::setprecision(3) << fast
        << " s, caught " << caught << ", compared " << pairs.size() << " pairs of "
        << count * (count - 1) / 2 << '\n';

    const auto classic = typical_seconds([&] {
        for (std::size_t i = 0; i < count; ++i) signatures[i] = classic_signature(texts.runs[i]);
    });
    double classic_error = 0;
    for (const auto& link : truth) {
        classic_error +=
            std::abs(estimate_similarity(signatures[link.a], signatures[link.b]) - link.similarity);
    }
    const auto single = typical_seconds([&] {
        for (std::size_t i = 0; i < count; ++i) {
            signatures[i] = one_permutation_signature(texts.runs[i]);
        }
    });
    double single_error = 0;
    for (const auto& link : truth) {
        single_error +=
            std::abs(estimate_similarity(signatures[link.a], signatures[link.b]) - link.similarity);
    }
    const auto pairs_measured = static_cast<double>(std::max<std::size_t>(1, truth.size()));
    out << "\nSketching on one thread\n  128 hashes a run: " << classic * 1e3 << " ms, mean error "
        << classic_error / pairs_measured << "\n  one hash a run:   " << single * 1e3
        << " ms, mean error " << single_error / pairs_measured << '\n';

    // What chaining would have done to the same links.
    const auto chains = group_by_chains(count, truth);
    double worst = 1.0;
    std::size_t below = 0;
    std::size_t members = 0;
    for (std::uint32_t i = 0; i < count; ++i) {
        if (chains[i] == i) continue;
        const auto similarity = jaccard(texts.runs[i], texts.runs[chains[i]]);
        worst = std::min(worst, similarity);
        below += similarity < settings.threshold ? 1U : 0U;
        ++members;
    }
    out << "\nIf similar texts were joined in chains, " << below << " of " << members
        << " members would be below the threshold against their lead (worst " << worst
        << "). Grouped around leads: 0.\n";

    auto keep_notices = settings;
    keep_notices.boilerplate_share = 2.0;
    const auto unfiltered = review(made.documents, keep_notices);
    out << "\nLegal notices left in: " << unfiltered.similar_pairs << " similar pairs instead of "
        << result.similar_pairs << ", " << unfiltered.count(Action::kReadChanges)
        << " emails called similar instead of " << result.count(Action::kReadChanges) << '\n';

    out << "\nWhole review\n";
    for (unsigned threads = 1; threads <= cores; threads *= 2) {
        settings.threads = threads;
        const auto took = typical_seconds([&] { (void)review(made.documents, settings); });
        out << "  " << threads << (threads == 1 ? " thread:  " : " threads: ") << took << " s\n";
    }
}

}  // namespace disclosure
