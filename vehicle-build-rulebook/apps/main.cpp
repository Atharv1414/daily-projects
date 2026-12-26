// The command line: check a rulebook, check an order, guide a choice, compare dates, count
// vehicles.

#include <charconv>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <sstream>

#include "bench.hpp"
#include "buildbook/analysis.hpp"
#include "buildbook/counter.hpp"
#include "buildbook/dimacs.hpp"
#include "buildbook/generator.hpp"
#include "buildbook/parser.hpp"
#include "buildbook/report.hpp"

namespace {

using namespace buildbook;

constexpr const char* kUsage = R"(usage: rulebook <command> [arguments]

  check   FILE [--date D] [--prove]     faults in the rulebook; exit code 1 if it has any
  order   FILE "CODES" [--date D]       is a complete order buildable, and the smallest fix if not
  choose  FILE "CODES" [--date D]       what is still open, required or ruled out after some picks
  changes FILE --from D --to D          what the rules starting and ending in between really change
  count   FILE [--date D]               exactly how many different vehicles can be built
  generate [--seed N] [--families N] [--rules N]   print a large rulebook with planted faults
  sat     FILE.cnf [--proof OUT]        solve a problem in DIMACS format
  bench                                 timings on this machine

Dates are YYYY-MM-DD; the default is 2027-01-15, the start of the sample rulebook's model year.
)";

struct UsageError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

class Arguments {
  public:
    Arguments(int argc, char** argv) {
        for (int i = 2; i < argc; ++i) {
            const std::string word = argv[i];
            if (!word.starts_with("--")) {
                plain_.push_back(word);
            } else if (word == "--prove") {
                named_[word] = "yes";
            } else if (i + 1 < argc) {
                named_[word] = argv[++i];
            } else {
                throw UsageError(word + " needs a value");
            }
        }
    }
    [[nodiscard]] const std::string& at(std::size_t i, const char* what) const {
        if (i >= plain_.size()) throw UsageError(std::string("missing ") + what);
        return plain_[i];
    }
    [[nodiscard]] bool has(const std::string& name) const { return named_.contains(name); }
    [[nodiscard]] std::string text(const std::string& name, const std::string& fallback) const {
        const auto it = named_.find(name);
        return it == named_.end() ? fallback : it->second;
    }
    [[nodiscard]] Date date(const std::string& name) const {
        const std::string value = text(name, "2027-01-15");
        const auto parsed = parse_date(value);
        if (!parsed) throw UsageError(name + " needs a date like 2027-03-01, not " + value);
        return *parsed;
    }
    [[nodiscard]] std::uint64_t number(const std::string& name, std::uint64_t fallback) const {
        const std::string value = text(name, std::to_string(fallback));
        std::uint64_t out = 0;
        const char* end = value.data() + value.size();
        const auto [stop, error] = std::from_chars(value.data(), end, out);
        if (error != std::errc{} || stop != end) {
            throw UsageError(name + " needs a whole number, not " + value);
        }
        return out;
    }

  private:
    std::vector<std::string> plain_;
    std::map<std::string, std::string> named_;
};

int run_count(const Arguments& args) {
    const Rulebook book = load_rulebook(args.at(0, "the rulebook file"));
    const auto start = std::chrono::steady_clock::now();
    const CountResult result = count_vehicles(book, args.date("--date"));
    const std::chrono::duration<double, std::milli> took = std::chrono::steady_clock::now() - start;
    if (!result.histogram) {
        std::cout << "Gave up after " << result.decisions << " decisions.\n";
        return 1;
    }
    const std::uint64_t total = result.total();
    std::cout << grouped(std::to_string(total)) << " different vehicles can be built\n";
    constexpr std::size_t kBand = 80;
    const Histogram& h = *result.histogram;
    for (std::size_t from = 0; from < h.size(); from += kBand) {
        std::uint64_t in_band = 0;
        for (std::size_t m = from; m < std::min(h.size(), from + kBand); ++m) in_band += h[m];
        const double share = static_cast<double>(in_band) / static_cast<double>(total);
        std::cout << std::setw(5) << from << " to " << std::setw(3) << from + kBand - 1 << " kg "
                  << std::setw(16) << grouped(std::to_string(in_band)) << "  "
                  << std::string(static_cast<std::size_t>(share * 60.0 + 0.5), '#') << "\n";
    }
    std::cout << result.decisions << " decisions, " << result.cache_hits << " parts reused, "
              << std::fixed << std::setprecision(0) << took.count() << " ms\n";
    return 0;
}

int run_sat(const Arguments& args) {
    const std::string& path = args.at(0, "the .cnf file");
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open " + path);
    std::ostringstream text;
    text << in.rdbuf();
    const Cnf cnf = parse_dimacs(text.str());
    ProofLog log;
    Solver solver;
    solver.log_proof_to(&log);
    solver.reserve_vars(cnf.vars);
    for (const Clause& c : cnf.clauses) solver.add_clause(c);
    if (solver.solve() == Result::Sat) {
        std::cout << "s SATISFIABLE\nv";
        for (Var v = 0; v < cnf.vars; ++v) std::cout << ' ' << Lit(v, !solver.model(v)).dimacs();
        std::cout << " 0\n";
        return 10;  // the exit codes SAT tools expect
    }
    const ProofVerdict verdict = check_proof(cnf, log, {});
    std::cout << "s UNSATISFIABLE\nc proof of " << verdict.checked << " steps "
              << (verdict.valid ? "confirmed" : "REJECTED: " + verdict.problem) << "\n";
    if (args.has("--proof")) std::ofstream(args.text("--proof", "")) << log.to_drat();
    return verdict.valid ? 20 : 1;
}

int run(int argc, char** argv) {
    if (argc < 2) throw UsageError("no command given");
    const std::string command = argv[1];
    const Arguments args(argc, argv);
    if (command == "check") {
        const Rulebook book = load_rulebook(args.at(0, "the rulebook file"));
        const Date date = args.date("--date");
        Analyser analyser(book, date);
        return print_health(std::cout, analyser, date, args.has("--prove")) ? 0 : 1;
    }
    if (command == "order" || command == "choose") {
        const Rulebook book = load_rulebook(args.at(0, "the rulebook file"));
        Analyser analyser(book, args.date("--date"));
        const Selection picks = parse_selection(book, args.at(1, "the option codes"));
        (command == "order" ? print_order : print_guide)(std::cout, analyser, picks);
        return 0;
    }
    if (command == "changes") {
        const Rulebook book = load_rulebook(args.at(0, "the rulebook file"));
        print_changes(std::cout, book, args.date("--from"), args.date("--to"));
        return 0;
    }
    if (command == "count") return run_count(args);
    if (command == "generate") {
        GeneratorOptions options;
        options.seed = args.number("--seed", options.seed);
        options.families = args.number("--families", options.families);
        options.rules = args.number("--rules", options.rules);
        std::cout << generate_book(options).book.to_text();
        return 0;
    }
    if (command == "sat") return run_sat(args);
    if (command == "bench") return run_benchmarks();
    if (command == "help" || command == "--help") {
        std::cout << kUsage;
        return 0;
    }
    throw UsageError("unknown command " + command);
}

}  // namespace

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const UsageError& e) {
        std::cerr << "rulebook: " << e.what() << "\n\n" << kUsage;
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "rulebook: " << e.what() << "\n";
        return 2;
    }
}
