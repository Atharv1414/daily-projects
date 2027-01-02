#include "disclosure/review.hpp"

#include <algorithm>
#include <cmath>
#include <optional>
#include <stdexcept>
#include <unordered_map>

#include "disclosure/cluster.hpp"
#include "disclosure/minhash.hpp"
#include "disclosure/parallel.hpp"
#include "disclosure/text.hpp"

namespace disclosure {
namespace {

void check(const ReviewSettings& s) {
    if (!(s.threshold > 0.0 && s.threshold <= 1.0)) {
        throw std::invalid_argument("the threshold must be above 0 and at most 1");
    }
    if (s.shingle_width == 0 || s.least_shingles == 0) {
        throw std::invalid_argument("the run width and the least number of runs must be positive");
    }
    if (!(s.boilerplate_share > 0.0)) {
        throw std::invalid_argument("the boilerplate share must be positive");
    }
}

std::vector<std::string> recipients(const Document& doc) {
    std::vector<std::string> out;
    out.reserve(doc.to.size());
    for (const auto& address : doc.to) out.push_back(normalise_address(address));
    std::ranges::sort(out);
    return out;
}

bool same_email(const Document& a, const ParsedEmail& pa, const Document& b,
                const ParsedEmail& pb) {
    return a.sent == b.sent && a.subject == b.subject && a.attachments == b.attachments &&
           recipients(a) == recipients(b) &&
           std::ranges::equal(pa.messages, pb.messages,
                              [](const Segment& x, const Segment& y) { return x.same_message(y); });
}

/// Earlier decisions about one email, gathered from every mailbox it was found in.
struct Coding {
    std::optional<DocIndex> privileged;
    std::optional<DocIndex> disclosed;
};

bool attachments_within(const Document& member, const Document& lead) {
    return std::ranges::all_of(member.attachments, [&](const std::string& item) {
        return std::ranges::find(lead.attachments, item) != lead.attachments.end();
    });
}

class Reviewer {
  public:
    Reviewer(const Corpus& corpus, const ReviewSettings& settings)
        : corpus_(corpus), settings_(settings), parsed_(parse_all(corpus, settings.threads)) {
        result_.decisions.resize(corpus.size());
        for (DocIndex doc = 0; doc < corpus.size(); ++doc) result_.decisions[doc].because_of = doc;
    }

    ReviewResult run() {
        drop_copies();
        drop_repeated();
        group_similar();
        find_conflicts();
        return std::move(result_);
    }

  private:
    void drop_copies() {
        std::unordered_map<std::uint64_t, std::vector<DocIndex>> seen;
        for (DocIndex doc = 0; doc < corpus_.size(); ++doc) {
            const auto key = combine(
                parsed_[doc].trail[0],
                hash_bytes(corpus_[doc].subject, static_cast<std::uint64_t>(corpus_[doc].sent)));
            auto& firsts = seen[key];
            const auto first = std::ranges::find_if(firsts, [&](DocIndex other) {
                return same_email(corpus_[doc], parsed_[doc], corpus_[other], parsed_[other]);
            });
            if (first == firsts.end()) {
                firsts.push_back(doc);
                unique_.push_back(doc);
            } else {
                result_.decisions[doc] = {Action::kSkipCopy, *first, 1.0};
            }
        }
    }

    void drop_repeated() {
        threads_ = analyse_threads(corpus_, parsed_, unique_);
        for (const auto doc : unique_) {
            if (const auto outer = threads_.contained_in[doc]) {
                result_.decisions[doc] = {Action::kSkipInLater, *outer, 1.0};
            } else {
                remaining_.push_back(doc);
            }
        }
        result_.altered = threads_.altered;
        result_.missing = threads_.missing;
    }

    void group_similar() {
        const auto texts = collect_texts(parsed_, remaining_, settings_);
        result_.boilerplate_runs = texts.boilerplate_runs;
        result_.too_short = texts.too_short;

        std::vector<Signature> signatures(texts.runs.size());
        parallel_for(texts.runs.size(), settings_.threads, [&](std::size_t i) {
            signatures[i] = one_permutation_signature(texts.runs[i]);
        });
        const auto banding = choose_banding(settings_.threshold, settings_.catch_target);
        const auto pairs = candidate_pairs(signatures, banding, settings_.threads);
        result_.compared_pairs = pairs.size();

        // The sketches only suggest pairs. Every decision rests on an exact comparison.
        std::vector<double> similarity(pairs.size());
        parallel_for(pairs.size(), settings_.threads, [&](std::size_t i) {
            similarity[i] = jaccard(texts.runs[pairs[i].first], texts.runs[pairs[i].second]);
        });
        std::vector<Link> links;
        for (std::size_t i = 0; i < pairs.size(); ++i) {
            if (similarity[i] >= settings_.threshold) {
                links.push_back({pairs[i].first, pairs[i].second, similarity[i]});
            }
        }
        result_.similar_pairs = links.size();

        std::vector<DocIndex> lead(texts.documents.size());
        std::vector<double> score(texts.documents.size(), 1.0);
        for (std::size_t t = 0; t < lead.size(); ++t) lead[t] = texts.documents[t].front();
        for (const auto& group : group_around_leads(texts.documents.size(), links)) {
            for (const auto& member : group.members) {
                lead[member.item] = texts.documents[group.lead].front();
                score[member.item] = member.similarity;
            }
        }
        for (std::size_t t = 0; t < lead.size(); ++t) {
            for (const auto doc : texts.documents[t]) {
                if (doc == lead[t]) continue;
                similar_.push_back({doc, lead[t]});
                // The words match, but something else in this email appears nowhere else.
                if (threads_.holds_unique_quote[doc]) continue;
                if (!attachments_within(corpus_[doc], corpus_[lead[t]])) continue;
                result_.decisions[doc] = {Action::kReadChanges, lead[t], score[t]};
            }
        }
    }

    void find_conflicts() {
        std::vector<Coding> coding(corpus_.size());
        for (DocIndex doc = 0; doc < corpus_.size(); ++doc) {
            const auto& decision = result_.decisions[doc];
            auto& whole = coding[decision.action == Action::kSkipCopy ? decision.because_of : doc];
            if (corpus_[doc].coding == "privileged" && !whole.privileged) whole.privileged = doc;
            if (corpus_[doc].coding == "disclose" && !whole.disclosed) whole.disclosed = doc;
        }
        const auto report = [&](const std::optional<DocIndex>& privileged,
                                const std::optional<DocIndex>& disclosed, Action link) {
            if (privileged && disclosed) {
                result_.conflicts.push_back({*privileged, *disclosed, link});
            }
        };
        for (const auto doc : unique_) {
            report(coding[doc].privileged, coding[doc].disclosed, Action::kSkipCopy);
            // Disclosing an email gives away everything quoted in it. The other way round is
            // normal: an ordinary email forwarded to a solicitor stays disclosable itself.
            const auto& decision = result_.decisions[doc];
            if (decision.action == Action::kSkipInLater) {
                report(coding[doc].privileged, coding[decision.because_of].disclosed,
                       Action::kSkipInLater);
            }
        }
        for (const auto& [doc, lead] : similar_) {
            report(coding[doc].privileged, coding[lead].disclosed, Action::kReadChanges);
            report(coding[lead].privileged, coding[doc].disclosed, Action::kReadChanges);
        }
    }

    struct Similar {
        DocIndex doc;
        DocIndex lead;
    };

    const Corpus& corpus_;
    const ReviewSettings& settings_;
    std::vector<ParsedEmail> parsed_;
    std::vector<DocIndex> unique_;
    std::vector<DocIndex> remaining_;
    std::vector<Similar> similar_;
    ThreadReport threads_;
    ReviewResult result_;
};

}  // namespace

std::string_view to_string(Action action) noexcept {
    switch (action) {
        case Action::kRead:
            return "read";
        case Action::kReadChanges:
            return "read the changes";
        case Action::kSkipCopy:
            return "copy";
        case Action::kSkipInLater:
            return "repeated in a later email";
    }
    return "";
}

std::size_t ReviewResult::count(Action action) const {
    return static_cast<std::size_t>(std::ranges::count(decisions, action, &Decision::action));
}

std::vector<ParsedEmail> parse_all(const Corpus& corpus, unsigned threads) {
    std::vector<ParsedEmail> parsed(corpus.size());
    parallel_for(corpus.size(), threads,
                 [&](std::size_t i) { parsed[i] = parse_email(corpus[i]); });
    return parsed;
}

TextSet collect_texts(const std::vector<ParsedEmail>& parsed,
                      const std::vector<DocIndex>& documents, const ReviewSettings& settings) {
    TextSet set;
    std::unordered_map<std::uint64_t, std::vector<std::size_t>> by_words;
    for (const auto doc : documents) {
        const auto& own = parsed[doc].messages[0].words;
        auto& same_hash = by_words[hash_words(own)];
        const auto known = std::ranges::find_if(same_hash, [&](std::size_t t) {
            return parsed[set.documents[t].front()].messages[0].words == own;
        });
        if (known != same_hash.end()) {
            set.documents[*known].push_back(doc);
            continue;
        }
        same_hash.push_back(set.documents.size());
        set.documents.push_back({doc});
    }
    set.runs.resize(set.documents.size());
    parallel_for(set.documents.size(), settings.threads, [&](std::size_t t) {
        set.runs[t] =
            shingles(parsed[set.documents[t].front()].messages[0].words, settings.shingle_width);
    });

    std::unordered_map<std::uint64_t, std::uint32_t> texts_with;
    for (const auto& runs : set.runs) {
        for (const auto run : runs) ++texts_with[run];
    }
    const auto limit =
        std::max(static_cast<double>(settings.boilerplate_floor),
                 std::ceil(settings.boilerplate_share * static_cast<double>(set.documents.size())));
    for (const auto& [run, count] : texts_with) {
        if (static_cast<double>(count) > limit) ++set.boilerplate_runs;
    }
    parallel_for(set.runs.size(), settings.threads, [&](std::size_t t) {
        std::erase_if(set.runs[t], [&](std::uint64_t run) {
            return static_cast<double>(texts_with.find(run)->second) > limit;
        });
    });

    // A short text such as "Noted, thanks" means whatever it replies to, so it is always read.
    std::size_t kept = 0;
    for (std::size_t t = 0; t < set.runs.size(); ++t) {
        if (set.runs[t].size() < settings.least_shingles) {
            set.too_short += set.documents[t].size();
            continue;
        }
        if (kept != t) {
            set.runs[kept] = std::move(set.runs[t]);
            set.documents[kept] = std::move(set.documents[t]);
        }
        ++kept;
    }
    set.runs.resize(kept);
    set.documents.resize(kept);
    return set;
}

ReviewResult review(const Corpus& corpus, const ReviewSettings& settings) {
    check(settings);
    return Reviewer{corpus, settings}.run();
}

}  // namespace disclosure
