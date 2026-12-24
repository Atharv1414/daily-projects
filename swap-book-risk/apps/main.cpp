#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <functional>
#include <map>
#include <string>
#include <string_view>
#include <vector>

#include "sbr/errors.hpp"
#include "sbr/risk.hpp"

namespace {

using namespace sbr;

struct Options {
    std::string command;
    std::string book_file;
    std::string out_file;
    std::size_t trades = 20000;
    std::size_t days = 500;
    std::uint64_t seed = 20261223;
    RiskConfig config;
};

const Date kToday(2026, 12, 23);

std::uint64_t parse_count(const std::string& text, const std::string& flag, std::uint64_t most) {
    char* end = nullptr;
    const unsigned long long value = std::strtoull(text.c_str(), &end, 10);
    if (text.empty() || text[0] == '-' || *end != '\0' || value == 0 || value > most) {
        throw InputError(flag + " needs a whole number from 1 to " + std::to_string(most));
    }
    return value;
}

Options parse(int argc, char** argv) {
    Options options;
    const std::vector<std::string> args(argv + 1, argv + argc);
    if (args.empty()) throw InputError("no command given");
    options.command = args[0];
    for (std::size_t i = 1; i < args.size(); i += 2) {
        const std::string& flag = args[i];
        if (i + 1 >= args.size()) throw InputError(flag + " needs a value");
        const std::string& value = args[i + 1];
        if (flag == "--book") {
            options.book_file = value;
        } else if (flag == "--out") {
            options.out_file = value;
        } else if (flag == "--trades") {
            options.trades = parse_count(value, flag, 2'000'000);
        } else if (flag == "--days") {
            options.days = parse_count(value, flag, 100'000);
        } else if (flag == "--seed") {
            options.seed = parse_count(value, flag, 1'000'000'000);
        } else if (flag == "--threads") {
            options.config.threads = static_cast<unsigned>(parse_count(value, flag, 256));
        } else if (flag == "--curve" && value == "linear") {
            options.config.interpolation = Interpolation::LogLinear;
        } else if (flag == "--curve" && value == "cubic") {
            options.config.interpolation = Interpolation::MonotoneCubic;
        } else {
            throw InputError("unknown option " + flag + " " + value);
        }
    }
    return options;
}

Book get_book(const Options& o) {
    return o.book_file.empty() ? sample_book(kToday, o.trades, o.seed) : load_book(o.book_file);
}

/// Pounds with thousands separators.
std::string pounds(double amount) {
    std::string digits = std::to_string(std::llround(std::abs(amount)));
    for (std::size_t i = digits.size(); i > 3; i -= 3) digits.insert(i - 3, ",");
    return (std::llround(amount) < 0 ? "-" : "") + digits;
}

double milliseconds(const std::function<void()>& work, int repeats = 5) {
    std::vector<double> times;
    for (int i = 0; i < repeats; ++i) {
        const auto start = std::chrono::steady_clock::now();
        work();
        const std::chrono::duration<double, std::milli> taken =
            std::chrono::steady_clock::now() - start;
        times.push_back(taken.count());
    }
    std::ranges::nth_element(times, times.begin() + repeats / 2);
    return times[static_cast<std::size_t>(repeats / 2)];
}

void show_curve(const Options& o) {
    const Market market = sample_market(kToday);
    const CalibratedCurve fitted(kToday, market.quotes, o.config.interpolation);
    std::printf("SONIA curve for %s: %zu quotes, %d Newton steps, worst error %.1e bp\n\n",
                kToday.iso().c_str(), market.quotes.size(), fitted.iterations(),
                fitted.worst_error() * 1e4);
    std::printf("tenor    quote  discount   next 3M forward\n");
    for (const OisQuote& q : market.quotes) {
        const Date d = q.tenor.after(kToday);
        std::printf("%5s  %6.3f%%  %.6f   %6.3f%%\n", q.tenor.str().c_str(), q.rate * 100.0,
                    fitted.curve().discount(d), fitted.curve().forward(d, d.add_months(3)) * 100.0);
    }
}

void show_risk(const Options& o) {
    const Book book = get_book(o);
    const Market market = sample_market(kToday);
    const RiskReport risk = adjoint_risk(book, market, o.config);
    const CalibratedCurve fitted(kToday, market.quotes, o.config.interpolation);
    const std::vector<double> hedge = hedge_notionals(risk, fitted);
    std::printf("%zu trades on %s, value GBP %s\n\n", book.size(), kToday.iso().c_str(),
                pounds(risk.value).c_str());
    std::printf("quote   delta, GBP per bp   par swap that hedges it\n");
    for (std::size_t i = 0; i < risk.delta.size(); ++i) {
        std::printf("%5s  %18s   %s fixed on GBP %sm\n", market.quotes[i].tenor.str().c_str(),
                    pounds(risk.delta[i]).c_str(), hedge[i] < 0.0 ? "receive" : "pay    ",
                    pounds(std::abs(hedge[i]) / 1e6).c_str());
    }
    std::printf("total  %18s\n\n", pounds(risk.total_delta()).c_str());

    std::printf("vega, GBP per bp of normal vol\nexpiry");
    for (const double l : market.vols.lengths()) std::printf(" %8.0fY swap", l);
    std::printf("\n");
    for (std::size_t e = 0; e < market.vols.expiries().size(); ++e) {
        std::printf("%5.2fY", market.vols.expiries()[e]);
        for (std::size_t l = 0; l < market.vols.lengths().size(); ++l) {
            std::printf(" %14s", pounds(risk.vega[e * market.vols.lengths().size() + l]).c_str());
        }
        std::printf("\n");
    }

    // Trade the hedge and measure again: this checks the numbers, not just prints them.
    Book hedged = book;
    for (std::size_t i = 0; i < hedge.size(); ++i) {
        if (hedge[i] == 0.0) continue;
        hedged.add({.id = "HEDGE-" + market.quotes[i].tenor.str(),
                    .side = hedge[i] > 0.0 ? Side::Pay : Side::Receive,
                    .notional = std::abs(hedge[i]),
                    .rate = market.quotes[i].rate,
                    .start = kToday,
                    .end = market.quotes[i].tenor.after(kToday)});
    }
    const RiskReport after = adjoint_risk(hedged, market, o.config);
    double worst = 0.0;
    for (const double d : after.delta) worst = std::max(worst, std::abs(d));
    std::printf("\nWith those %zu hedges added, the largest delta is GBP %.6f per bp\n",
                hedge.size(), worst);
}

void show_explain(const Options& o) {
    const Book book = get_book(o);
    const Market today = sample_market(kToday);
    const Date next_day = LondonCalendar::instance().following(kToday + 1);
    std::printf("From %s to %s, %zu trades, GBP\n\n", kToday.iso().c_str(), next_day.iso().c_str(),
                book.size());
    std::printf("%-10s %11s %12s %11s %10s %11s %11s %12s\n", "day", "carry", "delta", "gamma",
                "vega", "vanna", "unexplained", "actual");
    // An ordinary day, then the same shape ten times larger to show where the estimate gives out.
    const MarketMove base = sample_history(today, 40, 7).back();
    for (const double scale : {1.0, 3.0, 10.0}) {
        Market next = today;
        next.today = next_day;
        next.sonia = today.sonia.extended(0.0373);
        MarketMove move = base;
        for (double& q : move.quotes) q *= scale;
        for (double& v : move.vols) v *= scale;
        next = shifted(next, move);
        const PnlExplain p = explain(book, today, next, o.config);
        double largest = 0.0;
        for (const double q : move.quotes) largest = std::max(largest, std::abs(q) * 1e4);
        char label[32];
        std::snprintf(label, sizeof label, "%.0fbp move", largest);
        std::printf("%-10s %11s %12s %11s %10s %11s %11s %12s\n", label, pounds(p.carry).c_str(),
                    pounds(p.delta).c_str(), pounds(p.gamma).c_str(), pounds(p.vega).c_str(),
                    pounds(p.vanna).c_str(), pounds(p.unexplained()).c_str(),
                    pounds(p.actual).c_str());
    }
}

void show_var(const Options& o) {
    const Book book = get_book(o);
    const Market market = sample_market(kToday);
    const std::vector<MarketMove> moves = sample_history(market, o.days, o.seed);
    const auto now = [] { return std::chrono::steady_clock::now(); };
    const auto t0 = now();
    const Taylor taylor = expand(book, market, o.config);
    const auto t1 = now();
    const ScenarioResult r = run_scenarios(book, market, moves, taylor, o.config);
    const auto t2 = now();
    const auto ms = [](auto d) { return std::chrono::duration<double, std::milli>(d).count(); };

    std::printf("%zu trades, %zu days of invented history, GBP\n\n", book.size(), moves.size());
    std::printf("%-24s %14s %14s %18s\n", "", "99% VaR", "97.5% ES", "worst day's error");
    const auto row = [&](const char* name, const std::vector<double>& pnl) {
        double worst = 0.0;
        for (std::size_t i = 0; i < pnl.size(); ++i) {
            worst = std::max(worst, std::abs(pnl[i] - r.full[i]));
        }
        const TailRisk t = tail_risk(pnl);
        std::printf("%-24s %14s %14s %18s\n", name, pounds(t.var_99).c_str(),
                    pounds(t.es_975).c_str(), pounds(worst).c_str());
    };
    row("full revaluation", r.full);
    row("delta and vega", r.delta_only);
    row("with gamma and vanna", r.second_order);
    std::printf("\nGreeks %.0f ms, full revaluation %.0f ms on %u threads\n", ms(t1 - t0),
                ms(t2 - t1), o.config.threads);
}

void show_bench(const Options& o) {
    const Market market = sample_market(kToday);
    const std::size_t inputs = market.quotes.size() + market.vols.size();
    std::printf("%zu sensitivities (%zu quotes, %zu vols), median of 5 runs\n\n", inputs,
                market.quotes.size(), market.vols.size());
    std::printf("%8s %8s %10s %12s %12s %9s %12s\n", "trades", "threads", "value ms", "adjoint ms",
                "bumping ms", "speed-up", "worst gap");
    std::vector<unsigned> thread_counts{1};
    if (o.config.threads > 1) thread_counts.push_back(o.config.threads);
    for (const std::size_t trades : {std::size_t{1000}, std::size_t{20000}, std::size_t{100000}}) {
        const Book book = sample_book(kToday, trades, o.seed);
        for (const unsigned threads : thread_counts) {
            RiskConfig config = o.config;
            config.threads = threads;
            RiskReport fast;
            RiskReport slow;
            double value = 0.0;
            const double value_ms = milliseconds([&] {
                value = book_value(book, PricingContext(market, book, config.interpolation));
            });
            const double fast_ms = milliseconds([&] { fast = adjoint_risk(book, market, config); });
            const double slow_ms = milliseconds([&] { slow = bumped_risk(book, market, config); });
            // The gap is measured against the largest sensitivity of its kind.
            const auto gap = [](const std::vector<double>& a, const std::vector<double>& b) {
                double worst = 0.0;
                double scale = 0.0;
                for (std::size_t i = 0; i < a.size(); ++i) {
                    worst = std::max(worst, std::abs(a[i] - b[i]));
                    scale = std::max(scale, std::abs(b[i]));
                }
                return worst / scale;
            };
            const double worst = std::max(gap(fast.delta, slow.delta), gap(fast.vega, slow.vega));
            std::printf("%8zu %8u %10.2f %12.2f %12.1f %8.1fx %12.1e\n", trades, threads, value_ms,
                        fast_ms, slow_ms, slow_ms / fast_ms, worst);
            if (!(std::abs(value - fast.value) <= 1e-6 * std::abs(value) + 1e-3)) {
                throw std::runtime_error("the two ways of valuing the book disagree");
            }
        }
    }
}

void export_book(const Options& o) {
    if (o.out_file.empty()) throw InputError("export needs --out FILE");
    std::ofstream out(o.out_file);
    if (!out) throw InputError("cannot write " + o.out_file);
    const Book book = get_book(o);
    write_csv(book, out);
    out.close();
    if (!out) throw InputError("writing " + o.out_file + " failed");
    std::printf("Wrote %zu trades to %s\n", book.size(), o.out_file.c_str());
}

constexpr const char* kUsage =
    "usage: sbr COMMAND [options]\n\n"
    "  curve     fit the SONIA curve and show forward rates\n"
    "  risk      delta by quote, vega by expiry, and the hedge that flattens the book\n"
    "  explain   where a day's profit came from\n"
    "  var       99% VaR and 97.5% expected shortfall, full against estimated\n"
    "  bench     adjoint risk against bump and revalue\n"
    "  export    write the sample book as CSV\n\n"
    "  --trades N  --seed N  --days N  --threads N  --curve cubic|linear\n"
    "  --book FILE (use your own trades)  --out FILE (for export)\n";

}  // namespace

int main(int argc, char** argv) {
    const std::map<std::string, std::function<void(const Options&)>, std::less<>> commands = {
        {"curve", show_curve}, {"risk", show_risk},   {"explain", show_explain},
        {"var", show_var},     {"bench", show_bench}, {"export", export_book}};
    try {
        const Options options = parse(argc, argv);
        const auto command = commands.find(options.command);
        if (command == commands.end()) throw InputError("unknown command " + options.command);
        command->second(options);
        return 0;
    } catch (const sbr::InputError& error) {
        std::fprintf(stderr, "sbr: %s\n\n%s", error.what(), kUsage);
        return 2;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "sbr: %s\n", error.what());
        return 1;
    }
}
