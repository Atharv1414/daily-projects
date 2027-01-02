#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <string>
#include <vector>

#include "disclosure/corpus.hpp"

namespace disclosure {

/// One message inside an email: the author's own text, or an older message quoted below it.
struct Segment {
    std::string from;
    std::optional<std::int64_t> clock;  ///< Time shown above a quotation. No zone is given.
    std::vector<std::string> words;
    std::uint64_t hash = 0;  ///< Of sender and words.

    [[nodiscard]] bool same_message(const Segment& other) const {
        return hash == other.hash && from == other.from && words == other.words;
    }
};

/// An email taken apart. `messages[0]` is the author's own text and the rest get older.
struct ParsedEmail {
    std::vector<Segment> messages;
    std::vector<std::uint64_t> trail;  ///< trail[i] covers messages i, i+1, ... to the end.
};

/// Understands the two common layouts: "On <date>, <name> wrote:" with or without ">" marks, and
/// Outlook's "-----Original Message-----" block. Replies written between quoted lines are put
/// back with the author's own text.
[[nodiscard]] ParsedEmail parse_email(const Document& doc);

/// Whether a clock time shown in a quotation could be this email's sent time, in UTC or UK time.
[[nodiscard]] bool clock_matches(std::int64_t clock, std::int64_t sent) noexcept;

/// A quotation that doesn't say what the original said.
struct AlteredQuote {
    DocIndex original = 0;
    DocIndex quoted_in = 0;   ///< Earliest email carrying this version.
    std::size_t message = 0;  ///< Position in that email.
};

/// A quoted email that nobody handed over.
struct MissingEmail {
    std::string from;
    std::int64_t clock = 0;
    DocIndex quoted_in = 0;
    std::size_t message = 0;
};

struct ThreadReport {
    /// For each document, the later email that repeats all of it, if there is one.
    std::vector<std::optional<DocIndex>> contained_in;
    std::vector<AlteredQuote> altered;
    std::vector<MissingEmail> missing;
    /// Documents whose quotations hold something found nowhere else: a changed or missing email.
    std::vector<bool> holds_unique_quote;
};

/// Works through the documents listed in `unique`. `corpus` and `parsed` cover all documents.
[[nodiscard]] ThreadReport analyse_threads(const Corpus& corpus,
                                           const std::vector<ParsedEmail>& parsed,
                                           std::span<const DocIndex> unique);

}  // namespace disclosure
