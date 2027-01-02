#include "disclosure/load_file.hpp"

#include <array>
#include <istream>
#include <ostream>
#include <string_view>
#include <unordered_set>
#include <utility>

#include "disclosure/text.hpp"
#include "disclosure/uk_time.hpp"

namespace disclosure {
namespace {

constexpr std::string_view kQuote = "\xC3\xBE";    // thorn
constexpr std::string_view kNewline = "\xC2\xAE";  // registered trade mark
constexpr char kSeparator = '\x14';

constexpr std::array<std::string_view, 9> kColumns{
    "DOCID", "CUSTODIAN", "FROM", "TO", "SUBJECT", "SENTUTC", "ATTACH", "CODING", "TEXT"};

[[noreturn]] void fail(std::size_t line, const std::string& why) {
    throw LoadFileError("line " + std::to_string(line) + ": " + why);
}

std::string restore_newlines(std::string_view value) {
    std::string out;
    out.reserve(value.size());
    for (std::size_t i = 0; i < value.size();) {
        if (value.substr(i).starts_with(kNewline)) {
            out.push_back('\n');
            i += kNewline.size();
        } else {
            out.push_back(value[i++]);
        }
    }
    return out;
}

std::vector<std::string> split_record(std::string_view line, std::size_t number) {
    std::vector<std::string> out;
    while (true) {
        if (!line.starts_with(kQuote)) fail(number, "a value does not start with a thorn");
        line.remove_prefix(kQuote.size());
        const auto close = line.find(kQuote);
        if (close == std::string_view::npos) fail(number, "a value is not closed");
        out.push_back(restore_newlines(line.substr(0, close)));
        line.remove_prefix(close + kQuote.size());
        if (line.empty()) return out;
        if (line.front() != kSeparator) fail(number, "unexpected text between values");
        line.remove_prefix(1);
    }
}

std::vector<std::string> split_list(std::string_view text) {
    std::vector<std::string> out;
    while (!text.empty()) {
        const auto end = text.find(';');
        const auto item = trim(text.substr(0, end));
        if (!item.empty()) out.emplace_back(item);
        if (end == std::string_view::npos) break;
        text.remove_prefix(end + 1);
    }
    return out;
}

std::string join(const std::vector<std::string>& items) {
    std::string out;
    for (const auto& item : items) {
        if (!out.empty()) out += "; ";
        out += item;
    }
    return out;
}

void write_value(std::ostream& out, std::string_view value) {
    out << kQuote;
    for (std::size_t i = 0; i < value.size(); ++i) {
        if (value[i] == '\n') {
            out << kNewline;
        } else if (value[i] == kSeparator || value.substr(i).starts_with(kQuote)) {
            throw LoadFileError("a value contains a character the format reserves");
        } else if (value[i] != '\r') {
            out << value[i];
        }
    }
    out << kQuote;
}

}  // namespace

Corpus read_load_file(std::istream& in) {
    std::string line;
    if (!std::getline(in, line)) throw LoadFileError("the file is empty");
    std::string_view header = line;
    if (header.starts_with("\xEF\xBB\xBF")) header.remove_prefix(3);  // byte order mark
    if (header.ends_with('\r')) header.remove_suffix(1);
    const auto names = split_record(header, 1);

    std::array<std::size_t, kColumns.size()> where{};
    for (std::size_t c = 0; c < kColumns.size(); ++c) {
        std::size_t found = names.size();
        for (std::size_t i = 0; i < names.size(); ++i) {
            if (names[i] == kColumns[c]) found = i;
        }
        if (found == names.size()) fail(1, "no column called " + std::string{kColumns[c]});
        where[c] = found;
    }

    Corpus corpus;
    std::unordered_set<std::string> seen;
    for (std::size_t number = 2; std::getline(in, line); ++number) {
        std::string_view record = line;
        if (record.ends_with('\r')) record.remove_suffix(1);
        if (record.empty()) continue;
        auto values = split_record(record, number);
        if (values.size() != names.size()) {
            fail(number, "expected " + std::to_string(names.size()) + " values, found " +
                             std::to_string(values.size()));
        }
        Document doc;
        doc.id = std::move(values[where[0]]);
        doc.custodian = std::move(values[where[1]]);
        doc.from = std::move(values[where[2]]);
        doc.to = split_list(values[where[3]]);
        doc.subject = std::move(values[where[4]]);
        const auto sent = parse_iso(values[where[5]]);
        doc.attachments = split_list(values[where[6]]);
        doc.coding = std::move(values[where[7]]);
        doc.body = std::move(values[where[8]]);
        if (doc.id.empty()) fail(number, "no document number");
        if (!seen.insert(doc.id).second) fail(number, "document number " + doc.id + " is repeated");
        if (!sent) fail(number, "the sent date is not a UTC date and time");
        if (!doc.coding.empty() && doc.coding != "disclose" && doc.coding != "privileged") {
            fail(number, "unknown coding '" + doc.coding + "'");
        }
        doc.sent = *sent;
        corpus.push_back(std::move(doc));
    }
    return corpus;
}

void write_rows(std::ostream& out, const std::vector<std::vector<std::string>>& rows) {
    for (const auto& row : rows) {
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (i != 0) out << kSeparator;
            write_value(out, row[i]);
        }
        out << '\n';
    }
}

void write_load_file(std::ostream& out, const Corpus& corpus) {
    std::vector<std::vector<std::string>> row(1);
    row[0].assign(kColumns.begin(), kColumns.end());
    write_rows(out, row);
    for (const auto& doc : corpus) {
        row[0] = {doc.id,
                  doc.custodian,
                  doc.from,
                  join(doc.to),
                  doc.subject,
                  format_iso(doc.sent),
                  join(doc.attachments),
                  doc.coding,
                  doc.body};
        write_rows(out, row);
    }
}

}  // namespace disclosure
