#pragma once

#include <cstddef>
#include <string_view>
#include <vector>

#include "disclosure/corpus.hpp"
#include "disclosure/threading.hpp"

namespace disclosure {

struct ReviewSettings {
    double threshold = 0.75;          ///< Least share of four-word runs that similar texts share.
    std::size_t shingle_width = 4;    ///< Words in a run.
    std::size_t least_shingles = 8;   ///< Shorter texts are always read.
    double boilerplate_share = 0.05;  ///< Runs found in more texts than this are ignored...
    std::size_t boilerplate_floor = 50;  ///< ...as long as they are in at least this many.
    double catch_target = 0.999;  ///< Chance of comparing two texts that sit on the threshold.
    unsigned threads = 1;
};

enum class Action {
    kRead,         ///< Nothing else says this.
    kReadChanges,  ///< Like a document that is being read, so only the differences matter.
    kSkipCopy,     ///< The same email from another mailbox.
    kSkipInLater,  ///< A later email repeats all of it.
};

[[nodiscard]] std::string_view to_string(Action action) noexcept;

struct Decision {
    Action action = Action::kRead;
    DocIndex because_of = 0;  ///< The document that is read instead. Itself when read.
    double similarity = 1.0;
};

/// Two documents that earlier reviewers treated in ways that can't both be right.
struct CodingConflict {
    DocIndex privileged = 0;
    DocIndex disclosed = 0;
    Action link = Action::kRead;  ///< How the two are related.
};

struct ReviewResult {
    std::vector<Decision> decisions;  ///< One for each document, in corpus order.
    std::vector<AlteredQuote> altered;
    std::vector<MissingEmail> missing;
    std::vector<CodingConflict> conflicts;

    std::size_t boilerplate_runs = 0;
    std::size_t too_short = 0;
    std::size_t compared_pairs = 0;
    std::size_t similar_pairs = 0;

    [[nodiscard]] std::size_t count(Action action) const;
};

/// The distinct texts that take part in the similarity search, ready to compare.
struct TextSet {
    std::vector<std::vector<DocIndex>> documents;  ///< Documents sharing each text.
    std::vector<std::vector<std::uint64_t>> runs;  ///< Shingles left after boilerplate.
    std::size_t boilerplate_runs = 0;
    std::size_t too_short = 0;
};

[[nodiscard]] std::vector<ParsedEmail> parse_all(const Corpus& corpus, unsigned threads);

[[nodiscard]] TextSet collect_texts(const std::vector<ParsedEmail>& parsed,
                                    const std::vector<DocIndex>& documents,
                                    const ReviewSettings& settings);

/// Decides what a person must read. The result does not depend on the number of threads.
[[nodiscard]] ReviewResult review(const Corpus& corpus, const ReviewSettings& settings);

}  // namespace disclosure
