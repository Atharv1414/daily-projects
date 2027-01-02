#include <algorithm>
#include <charconv>
#include <chrono>
#include <exception>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <optional>
#include <ranges>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>

#include "disclosure/diff.hpp"
#include "disclosure/generator.hpp"
#include "disclosure/load_file.hpp"
#include "disclosure/review.hpp"
#include "disclosure/uk_time.hpp"
#include "measure.hpp"

namespace {

using namespace disclosure;

constexpr std::string_view kUsage =
    R"(sifter: cut a disclosure email set down to what a person must read

  sifter generate OUT.dat [--documents 20000] [--seed 7]
  sifter review IN.dat [--out OVERLAY.dat] [--threshold 0.75] [--threads N]
  sifter diff IN.dat FIRST_ID SECOND_ID
  sifter measure [--documents 20000] [--seed 7]
)";

class UsageError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

class Arguments {
  public:
    Arguments(int count, char** values) {
        for (int i = 2; i < count; ++i) {
            const std::string_view word = values[i];
            if (!word.starts_with("--")) {
                plain_.emplace_back(word);
            } else if (i + 1 < count) {
                options_[std::string{word.substr(2)}] = values[++i];
            } else {
                throw UsageError(std::string{word} + " needs a value");
            }
        }
    }

    [[nodiscard]] std::string plain(std::size_t i, std::string_view what) const {
        if (i >= plain_.size()) throw UsageError("missing " + std::string{what});
        return plain_[i];
    }

    [[nodiscard]] std::optional<std::string> text(const std::string& name) {
        used_.push_back(name);
        const auto found = options_.find(name);
        if (found == options_.end()) return std::nullopt;
        return found->second;
    }

    [[nodiscard]] std::size_t whole(const std::string& name, std::size_t fallback) {
        const auto value = text(name);
        if (!value) return fallback;
        std::size_t out = 0;
        const auto* end = value->data() + value->size();
        const auto result = std::from_chars(value->data(), end, out);
        if (result.ec != std::errc{} || result.ptr != end || out == 0) {
            throw UsageError("--" + name + " must be a whole number above 0");
        }
        return out;
    }

    [[nodiscard]] double fraction(const std::string& name, double fallback) {
        const auto value = text(name);
        if (!value) return fallback;
        try {
            std::size_t used = 0;
            const auto out = std::stod(*value, &used);
            if (used == value->size()) return out;
        } catch (const std::logic_error&) {
            // Falls through to the message below.
        }
        throw UsageError("--" + name + " must be a number");
    }

    void finish() const {
        for (const auto& [name, value] : options_) {
            if (std::ranges::find(used_, name) == used_.end()) {
                throw UsageError("unknown option --" + name);
            }
        }
    }

  private:
    std::vector<std::string> plain_;
    std::map<std::string, std::string> options_;
    std::vector<std::string> used_;
};

Corpus load(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) throw std::runtime_error("cannot open " + path);
    return read_load_file(in);
}

std::ofstream create(const std::string& path) {
    std::ofstream out(path, std::ios::binary);
    if (!out) throw std::runtime_error("cannot write " + path);
    return out;
}

void close(std::ofstream& out, const std::string& path) {
    out.close();
    if (!out) throw std::runtime_error("could not finish writing " + path);
}

void print_share(std::string_view label, std::size_t part, std::size_t whole) {
    const auto share =
        whole == 0 ? 0.0 : 100.0 * static_cast<double>(part) / static_cast<double>(whole);
    std::cout << "  " << std::left << std::setw(34) << label << std::right << std::setw(8) << part
              << std::setw(8) << std::fixed << std::setprecision(1) << share << "%\n";
}

void print_report(const Corpus& corpus, const ReviewResult& result) {
    constexpr std::size_t kShown = 4;
    std::cout << corpus.size() << " emails\n";
    print_share("read in full", result.count(Action::kRead), corpus.size());
    print_share("read only the changes", result.count(Action::kReadChanges), corpus.size());
    print_share("skip: copy from another mailbox", result.count(Action::kSkipCopy), corpus.size());
    print_share("skip: repeated in a later email", result.count(Action::kSkipInLater),
                corpus.size());

    const auto parsed = parse_all(corpus, 1);
    std::cout << "\nQuotations that don't match the original: " << result.altered.size() << '\n';
    for (const auto& a : result.altered | std::views::take(kShown)) {
        std::cout << "  " << corpus[a.original].id << " as quoted in " << corpus[a.quoted_in].id
                  << " by " << corpus[a.quoted_in].from << "\n    "
                  << render_diff(diff_words(parsed[a.original].messages[0].words,
                                            parsed[a.quoted_in].messages[a.message].words),
                                 5)
                  << '\n';
    }
    std::cout << "\nEmails quoted but never handed over: " << result.missing.size() << '\n';
    for (const auto& m : result.missing | std::views::take(kShown)) {
        std::cout << "  from " << m.from << ", " << format_clock(m.clock, true) << ", quoted in "
                  << corpus[m.quoted_in].id << '\n';
    }
    std::cout << "\nPrivileged and disclosed at once: " << result.conflicts.size() << '\n';
    for (const auto& c : result.conflicts | std::views::take(kShown)) {
        std::cout << "  " << corpus[c.privileged].id << " is privileged, " << corpus[c.disclosed].id
                  << " is to be disclosed (" << to_string(c.link) << ")\n";
    }
}

void write_overlay(const std::string& path, const Corpus& corpus, const ReviewResult& result) {
    std::vector<std::vector<std::string>> rows{{"DOCID", "ACTION", "READ_INSTEAD", "SIMILARITY"}};
    for (std::size_t i = 0; i < corpus.size(); ++i) {
        const auto& d = result.decisions[i];
        rows.push_back({corpus[i].id, std::string{to_string(d.action)},
                        d.action == Action::kRead ? "" : corpus[d.because_of].id,
                        std::to_string(d.similarity).substr(0, 5)});
    }
    auto out = create(path);
    write_rows(out, rows);
    close(out, path);
    std::cout << "\nWrote " << path << '\n';
}

int run(int argc, char** argv) {
    const std::string_view command = argc > 1 ? argv[1] : "help";
    Arguments args(argc, argv);
    if (command == "generate") {
        const auto path = args.plain(0, "the file to write");
        const auto documents = args.whole("documents", 20000);
        const auto seed = args.whole("seed", 7);
        args.finish();
        const auto made = generate_corpus(documents, seed);
        auto out = create(path);
        write_load_file(out, made.documents);
        close(out, path);
        std::cout << "Wrote " << made.documents.size() << " emails to " << path << '\n';
    } else if (command == "review") {
        const auto corpus = load(args.plain(0, "the load file"));
        ReviewSettings settings;
        settings.threshold = args.fraction("threshold", settings.threshold);
        settings.threads = static_cast<unsigned>(std::min<std::size_t>(
            256, args.whole("threads", std::max(1U, std::thread::hardware_concurrency()))));
        const auto overlay = args.text("out");
        args.finish();
        const auto start = std::chrono::steady_clock::now();
        const auto result = review(corpus, settings);
        const std::chrono::duration<double> took = std::chrono::steady_clock::now() - start;
        print_report(corpus, result);
        std::cout << "\nReviewed in " << std::setprecision(2) << took.count() << " s\n";
        if (overlay) write_overlay(*overlay, corpus, result);
    } else if (command == "diff") {
        const auto corpus = load(args.plain(0, "the load file"));
        args.finish();
        const auto find = [&](const std::string& id) -> const Document& {
            const auto at = std::ranges::find(corpus, id, &Document::id);
            if (at == corpus.end()) throw std::runtime_error("no document called " + id);
            return *at;
        };
        const auto own = [](const Document& doc) { return parse_email(doc).messages[0].words; };
        std::cout << render_diff(diff_words(own(find(args.plain(1, "the first document"))),
                                            own(find(args.plain(2, "the second document")))))
                  << '\n';
    } else if (command == "measure") {
        const auto documents = args.whole("documents", 20000);
        const auto seed = args.whole("seed", 7);
        args.finish();
        measure(std::cout, documents, seed);
    } else if (command == "help" || command == "--help") {
        std::cout << kUsage;
    } else {
        throw UsageError("unknown command " + std::string{command});
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const UsageError& problem) {
        std::cerr << problem.what() << "\n\n" << kUsage;
        return 2;
    } catch (const std::exception& problem) {
        std::cerr << "error: " << problem.what() << '\n';
        return 1;
    }
}
