#include "disclosure/threading.hpp"

#include <algorithm>
#include <map>
#include <string_view>
#include <tuple>
#include <unordered_map>
#include <utility>

#include "disclosure/text.hpp"
#include "disclosure/uk_time.hpp"

namespace disclosure {
namespace {

struct Line {
    std::size_t depth = 0;  ///< Number of ">" marks in front.
    std::string_view text;
};

struct Draft {
    std::string from;
    std::optional<std::int64_t> clock;
    std::optional<std::size_t> depth;  ///< Unknown until the first line of text arrives.
    std::string text;
};

std::vector<Line> split_lines(std::string_view body) {
    std::vector<Line> lines;
    while (!body.empty()) {
        const auto end = body.find('\n');
        auto text = trim(body.substr(0, end));
        std::size_t depth = 0;
        while (text.starts_with('>')) {
            ++depth;
            text = trim(text.substr(1));
        }
        lines.push_back({depth, text});
        if (end == std::string_view::npos) break;
        body.remove_prefix(end + 1);
    }
    return lines;
}

/// "On 4 March 2026 at 10:22, Jo Bell <jo@example.org> wrote:"
std::optional<Draft> read_attribution(std::string_view line) {
    constexpr std::string_view kStart = "On ";
    constexpr std::string_view kEnd = " wrote:";
    if (!line.starts_with(kStart) || !line.ends_with(kEnd)) return std::nullopt;
    line.remove_prefix(kStart.size());
    line.remove_suffix(kEnd.size());
    const auto comma = line.find(',');
    if (comma == std::string_view::npos) return std::nullopt;
    const auto clock = parse_clock(line.substr(0, comma));
    if (!clock) return std::nullopt;  // an ordinary sentence such as "On Monday, he wrote:"
    return Draft{normalise_address(line.substr(comma + 1)), clock, std::nullopt, {}};
}

/// Reads Outlook's header block starting at `i`, and moves `i` past it.
std::optional<Draft> read_outlook(const std::vector<Line>& lines, std::size_t& i) {
    if (lines[i].text != "-----Original Message-----") return std::nullopt;
    Draft draft;
    auto next = i + 1;
    for (; next < lines.size() && !lines[next].text.empty(); ++next) {
        const auto text = lines[next].text;
        if (text.starts_with("From:")) draft.from = normalise_address(text.substr(5));
        if (text.starts_with("<")) draft.from = normalise_address(text);  // a wrapped From line
        if (text.starts_with("Sent:")) draft.clock = parse_clock(text.substr(5));
    }
    if (draft.from.empty()) return std::nullopt;
    i = next;
    return draft;
}

/// The message a line of text belongs to. Text with fewer ">" marks than the current message was
/// typed between quoted lines by somebody further up.
Draft& owner_of(std::vector<Draft>& drafts, std::size_t depth) {
    auto& current = drafts.back();
    if (!current.depth) current.depth = depth;
    for (auto it = drafts.rbegin(); it != drafts.rend(); ++it) {
        if (it->depth.value_or(0) <= depth) return *it;
    }
    return drafts.front();
}

bool attachments_covered(const Document& inner, const Document& outer) {
    return std::ranges::all_of(inner.attachments, [&](const std::string& item) {
        return std::ranges::find(outer.attachments, item) != outer.attachments.end();
    });
}

/// Whether the end of `outer`, from message `start`, repeats the whole of `inner`.
bool repeats(const ParsedEmail& outer, std::size_t start, const ParsedEmail& inner) {
    if (outer.messages.size() - start != inner.messages.size()) return false;
    for (std::size_t i = 0; i < inner.messages.size(); ++i) {
        if (!outer.messages[start + i].same_message(inner.messages[i])) return false;
    }
    return true;
}

}  // namespace

ParsedEmail parse_email(const Document& doc) {
    const auto lines = split_lines(doc.body);
    std::vector<Draft> drafts(1);
    drafts[0].from = normalise_address(doc.from);
    drafts[0].depth = 0;
    for (std::size_t i = 0; i < lines.size(); ++i) {
        const auto& line = lines[i];
        if (line.text.empty()) continue;
        if (auto quoted = read_outlook(lines, i)) {
            drafts.push_back(std::move(*quoted));
            continue;
        }
        if (auto quoted = read_attribution(line.text)) {
            drafts.push_back(std::move(*quoted));
            continue;
        }
        if (line.text.starts_with("On ")) {  // an attribution wrapped over several lines
            std::string joined{line.text};
            std::optional<Draft> quoted;
            auto next = i + 1;
            for (; !quoted && next < lines.size() && next <= i + 3; ++next) {
                joined += " ";
                joined += lines[next].text;
                quoted = read_attribution(joined);
            }
            if (quoted) {
                drafts.push_back(std::move(*quoted));
                i = next - 1;
                continue;
            }
        }
        auto& owner = owner_of(drafts, line.depth);
        owner.text += line.text;
        owner.text += '\n';
    }

    ParsedEmail out;
    for (auto& draft : drafts) {
        Segment message;
        message.words = words(draft.text);
        message.hash = combine(hash_bytes(draft.from), hash_words(message.words));
        message.from = std::move(draft.from);
        message.clock = draft.clock;
        out.messages.push_back(std::move(message));
    }
    out.trail.resize(out.messages.size());
    std::uint64_t state = 0;
    for (auto i = out.messages.size(); i-- > 0;) {
        state = combine(out.messages[i].hash, state);
        out.trail[i] = state;
    }
    return out;
}

bool clock_matches(std::int64_t clock, std::int64_t sent) noexcept {
    const auto minute = [](std::int64_t t) { return t - t % 60; };
    return clock == minute(sent) || clock == minute(sent + uk_offset(sent));
}

ThreadReport analyse_threads(const Corpus& corpus, const std::vector<ParsedEmail>& parsed,
                             std::span<const DocIndex> unique) {
    ThreadReport report;
    report.contained_in.resize(corpus.size());
    report.holds_unique_quote.resize(corpus.size(), false);

    std::unordered_map<std::uint64_t, std::vector<DocIndex>> by_trail;
    struct Dated {
        DocIndex doc;
        bool uk_time;  ///< Filed under UK clock time, as quotations are normally written.
    };
    std::map<std::pair<std::string_view, std::int64_t>, std::vector<Dated>> by_sender_and_minute;
    for (const auto doc : unique) {
        by_trail[parsed[doc].trail[0]].push_back(doc);
        const auto sent = corpus[doc].sent - corpus[doc].sent % 60;
        const std::string_view from = parsed[doc].messages[0].from;
        const auto offset = uk_offset(sent);
        by_sender_and_minute[{from, sent + offset}].push_back({doc, true});
        if (offset != 0) by_sender_and_minute[{from, sent}].push_back({doc, false});
    }

    // Longest trail first, then latest. An email that repeats another therefore always points at
    // one that is not itself repeated elsewhere.
    std::vector<DocIndex> order(unique.begin(), unique.end());
    std::ranges::sort(order, [&](DocIndex a, DocIndex b) {
        return std::tuple{parsed[b].messages.size(), corpus[b].sent, a} <
               std::tuple{parsed[a].messages.size(), corpus[a].sent, b};
    });
    for (const auto outer : order) {
        const auto& email = parsed[outer];
        for (std::size_t i = 1; i < email.messages.size(); ++i) {
            const auto found = by_trail.find(email.trail[i]);
            if (found == by_trail.end()) continue;
            for (const auto inner : found->second) {
                if (inner == outer || report.contained_in[inner]) continue;
                const auto& clock = email.messages[i].clock;
                if (clock && !clock_matches(*clock, corpus[inner].sent)) continue;
                if (!attachments_covered(corpus[inner], corpus[outer])) continue;
                if (repeats(email, i, parsed[inner])) report.contained_in[inner] = outer;
            }
        }
    }

    // Oldest first, so a changed or missing email is reported where it first appears.
    std::ranges::sort(order, [&](DocIndex a, DocIndex b) {
        return std::pair{corpus[a].sent, a} < std::pair{corpus[b].sent, b};
    });
    std::map<std::pair<DocIndex, std::uint64_t>, bool> altered_seen;
    // Keys view strings owned by `parsed`. Spelled out because std::pair{from, clock} would copy
    // the string and leave the key pointing at the dead copy.
    using SenderAndMinute = std::pair<std::string_view, std::int64_t>;
    std::map<SenderAndMinute, bool> missing_seen;
    for (const auto doc : order) {
        const auto& messages = parsed[doc].messages;
        for (std::size_t i = 1; i < messages.size(); ++i) {
            const auto& quoted = messages[i];
            if (!quoted.clock) continue;
            std::vector<DocIndex> originals;
            bool faithful = false;
            const auto found = by_sender_and_minute.find({quoted.from, *quoted.clock});
            if (found != by_sender_and_minute.end()) {
                for (const auto& [original, uk_time] : found->second) {
                    faithful |= parsed[original].messages[0].words == quoted.words;
                    // In summer two emails an hour apart can share a clock time. One filed under
                    // UTC counts only if the words agree; otherwise it is a different email.
                    if (uk_time) originals.push_back(original);
                }
            }
            if (faithful) continue;
            report.holds_unique_quote[doc] = true;
            if (originals.empty()) {
                if (missing_seen.emplace(SenderAndMinute{quoted.from, *quoted.clock}, true)
                        .second) {
                    report.missing.push_back({quoted.from, *quoted.clock, doc, i});
                }
                continue;
            }
            // Two emails from one person in one minute: it is unclear which was quoted, so the
            // one closest in length is shown.
            const auto distance = [&](DocIndex d) {
                const auto a = std::ssize(parsed[d].messages[0].words);
                const auto b = std::ssize(quoted.words);
                return a > b ? a - b : b - a;
            };
            const auto original = *std::ranges::min_element(originals, {}, distance);
            if (altered_seen.emplace(std::pair{original, quoted.hash}, true).second) {
                report.altered.push_back({original, doc, i});
            }
        }
    }
    return report;
}

}  // namespace disclosure
