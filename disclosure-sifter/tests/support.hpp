#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "disclosure/corpus.hpp"
#include "disclosure/uk_time.hpp"

namespace disclosure::test {

inline constexpr std::int64_t kWinter = 1768471320;  // 15 January 2026, 10:02 UTC

/// Eighteen varied words and a few more chosen by `n`, so different n give unrelated texts.
inline std::string text_about(int n) {
    std::string out;
    for (int i = 0; i < 24; ++i) out += "word" + std::to_string(n * 1000 + i) + " ";
    return out;
}

inline Document email(std::string id, std::string from, std::int64_t sent, std::string body) {
    Document doc;
    doc.id = std::move(id);
    doc.custodian = "Moira";
    doc.from = std::move(from);
    doc.to = {"b@dock.example"};
    doc.subject = "Wall";
    doc.sent = sent;
    doc.body = std::move(body);
    return doc;
}

/// A reply with the original quoted under it in the ">" style, showing UK time.
inline std::string quoting(const std::string& own, const std::string& sender, std::int64_t sent,
                           const std::string& original) {
    std::string out = own + "\n\nOn " + format_clock(sent + uk_offset(sent), true) + ", Someone <" +
                      sender + "> wrote:\n> ";
    for (const char c : original) {
        out += c;
        if (c == '\n') out += "> ";
    }
    return out + "\n";
}

}  // namespace disclosure::test
