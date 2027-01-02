#pragma once

#include <cstddef>
#include <cstdint>
#include <set>
#include <string>
#include <utility>

#include "disclosure/corpus.hpp"

namespace disclosure {

/// What the generator did on purpose, recorded while doing it and never read by the sifter.
struct PlantedTruth {
    using Message = std::pair<std::string, std::int64_t>;  ///< Sender and sent time.
    std::set<Message> altered;   ///< Originals that somebody misquoted in a collected reply.
    std::set<Message> missing;   ///< Quoted in the collection but deleted from every mailbox.
    std::set<Message> repeated;  ///< A collected later email repeats all of it.
    std::set<Message> not_repeated;
    std::size_t copies = 0;
};

struct GeneratedCorpus {
    Corpus documents;
    PlantedTruth truth;
};

/// Invents the mailboxes of a dispute about a leaking dock wall. The same seed always gives the
/// same documents, on every compiler.
[[nodiscard]] GeneratedCorpus generate_corpus(std::size_t documents, std::uint64_t seed);

}  // namespace disclosure
