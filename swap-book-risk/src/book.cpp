#include "sbr/book.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <istream>
#include <numbers>
#include <ostream>
#include <random>
#include <unordered_set>
#include <utility>

#include "sbr/errors.hpp"

namespace sbr {
namespace {

constexpr const char* kHeader = "id,kind,side,position,notional,rate,start,end,amortisation,expiry";

void check(const Trade& t) {
    const auto fail = [&t](const std::string& why) {
        throw InputError("trade " + (t.id.empty() ? std::string("(no id)") : t.id) + ": " + why);
    };
    if (t.id.empty()) fail("needs an id");
    if (t.id.find_first_of(",\"\r\n") != std::string::npos) fail("id has a character CSV reserves");
    if (!std::isfinite(t.notional) || t.notional <= 0.0) fail("notional must be positive");
    if (!std::isfinite(t.rate) || std::abs(t.rate) > 0.5) fail("fixed rate is out of range");
    if (t.end <= t.start) fail("must end after it starts");
    if (t.end - t.start > 366 * 60) fail("longer than 60 years");
    if (!(t.amortisation >= 0.0) || t.amortisation >= 1.0) fail("amortisation must be in [0, 1)");
    if (t.kind == Kind::Swaption) {
        if (t.expiry > t.start) fail("the option must expire on or before the swap starts");
        if (t.expiry.serial() <= 0) fail("a swaption needs an expiry");
        if (t.amortisation != 0.0) fail("options on amortising swaps are not supported");
    } else if (t.sold) {
        fail("only a swaption can be sold");
    }
}

std::vector<std::string> split(const std::string& line) {
    std::vector<std::string> fields(1);
    for (const char c : line) {
        if (c == ',') {
            fields.emplace_back();
        } else if (c != '\r') {
            fields.back() += c;
        }
    }
    return fields;
}

double parse_number(const std::string& text, const char* field) {
    char* end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (text.empty() || end != text.c_str() + text.size() || !std::isfinite(value)) {
        throw InputError(std::string(field) + " is not a number: '" + text + "'");
    }
    return value;
}

template <class Value>
Value choose(const std::string& text, const char* field, const std::string& first, Value a,
             const std::string& second, Value b) {
    if (text == first) return a;
    if (text == second) return b;
    throw InputError(std::string(field) + " must be " + first + " or " + second + ", not '" + text +
                     "'");
}

}  // namespace

void Book::add(Trade trade) {
    check(trade);
    const auto& calendar = LondonCalendar::instance();
    if (trade.kind == Kind::Swaption && !calendar.is_business_day(trade.expiry)) {
        throw InputError("trade " + trade.id + ": expiry must be a London business day");
    }
    CompiledTrade compiled{.kind = trade.kind,
                           .sign = trade.side == Side::Pay ? 1.0 : -1.0,
                           .direction = trade.sold ? -1.0 : 1.0,
                           .rate = trade.rate,
                           .expiry = trade.expiry,
                           .length = year_fraction(trade.start, trade.end),
                           .first_coupon = static_cast<std::uint32_t>(coupons_.size()),
                           .coupons = 0};
    const std::vector<Period> schedule = make_schedule(trade.start, trade.end);
    if (schedule.empty()) throw InputError("trade " + trade.id + ": has no coupon");
    double outstanding = 1.0;
    for (const Period& p : schedule) {
        if (outstanding <= 1e-12) break;
        coupons_.push_back(
            {p.start, p.end, year_fraction(p.start, p.end), trade.notional * outstanding});
        outstanding = std::max(0.0, outstanding - trade.amortisation);
        ++compiled.coupons;
    }
    last_date_ = std::max(last_date_, coupons_.back().end);
    compiled_.push_back(compiled);
    trades_.push_back(std::move(trade));
}

void write_csv(const Book& book, std::ostream& out) {
    out << kHeader << '\n';
    std::array<char, 64> number{};
    const auto put = [&](double value) {
        std::snprintf(number.data(), number.size(), "%.17g", value);
        out << number.data();
    };
    for (const Trade& t : book.trades()) {
        const bool option = t.kind == Kind::Swaption;
        out << t.id << ',' << (option ? "swaption" : "swap") << ','
            << (t.side == Side::Pay ? "pay" : "receive") << ',' << (t.sold ? "sold" : "bought")
            << ',';
        put(t.notional);
        out << ',';
        put(t.rate);
        out << ',' << t.start.iso() << ',' << t.end.iso() << ',';
        put(t.amortisation);
        out << ',' << (option ? t.expiry.iso() : "") << '\n';
    }
}

Book read_csv(std::istream& in) {
    std::string line;
    if (!std::getline(in, line)) throw InputError("the book is empty");
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line != kHeader) throw InputError(std::string("line 1: expected the header ") + kHeader);
    Book book;
    std::unordered_set<std::string> seen;
    for (std::size_t number = 2; std::getline(in, line); ++number) {
        if (line.empty() || line == "\r") continue;
        try {
            const std::vector<std::string> f = split(line);
            if (f.size() != 10) {
                throw InputError("expected 10 fields, found " + std::to_string(f.size()));
            }
            Trade t;
            t.id = f[0];
            t.kind = choose(f[1], "kind", "swap", Kind::Swap, "swaption", Kind::Swaption);
            t.side = choose(f[2], "side", "pay", Side::Pay, "receive", Side::Receive);
            t.sold = choose(f[3], "position", "bought", false, "sold", true);
            t.notional = parse_number(f[4], "notional");
            t.rate = parse_number(f[5], "rate");
            t.start = Date::parse(f[6]);
            t.end = Date::parse(f[7]);
            t.amortisation = parse_number(f[8], "amortisation");
            if (t.kind == Kind::Swaption) t.expiry = Date::parse(f[9]);
            if (!seen.insert(t.id).second) throw InputError("trade " + t.id + " appears twice");
            book.add(std::move(t));
        } catch (const InputError& error) {
            throw InputError("line " + std::to_string(number) + ": " + error.what());
        }
    }
    return book;
}

Book load_book(const std::filesystem::path& path) {
    std::ifstream in(path);
    if (!in) throw InputError("cannot open " + path.string());
    return read_csv(in);
}

Book sample_book(Date today, std::size_t trades, std::uint64_t seed) {
    std::mt19937_64 engine(seed);
    const auto uniform = [&engine] {
        return (static_cast<double>(engine() >> 11) + 0.5) * 0x1.0p-53;
    };
    const auto normal = [&uniform] {
        const double radius = std::sqrt(-2.0 * std::log(uniform()));
        return radius * std::cos(2.0 * std::numbers::pi * uniform());
    };
    const auto pick = [&uniform](const auto& options) {
        const double position = uniform() * static_cast<double>(options.size());
        return options[std::min(static_cast<std::size_t>(position), options.size() - 1)];
    };
    const std::array<int, 12> lengths = {1, 2, 2, 3, 5, 5, 5, 7, 10, 10, 15, 30};
    const std::array<int, 7> expiries = {3, 6, 12, 24, 60, 60, 120};
    const auto& calendar = LondonCalendar::instance();

    Book book;
    for (std::size_t i = 0; i < trades; ++i) {
        Trade t;
        std::array<char, 32> id{};
        std::snprintf(id.data(), id.size(), "T%06zu", i + 1);
        t.id = id.data();
        // Typical size 15 million pounds, occasionally hundreds, in round 100,000s.
        const double notional = 15e6 * std::exp(1.1 * normal());
        t.notional = std::max(1.0, std::round(notional / 1e5)) * 1e5;
        const int years = pick(lengths);
        if (i % 7 == 6) {
            t.kind = Kind::Swaption;
            t.side = uniform() < 0.5 ? Side::Pay : Side::Receive;
            t.sold = uniform() < 0.45;
            const int age = static_cast<int>(uniform() * 60.0);
            t.expiry = calendar.modified_following((today - age).add_months(pick(expiries)));
            t.start = t.expiry;
            t.end = t.start.add_months(12 * years);
            t.rate = std::round((0.0395 + 0.0055 * normal()) * 1e4) / 1e4;
        } else {
            // Clients hedge mortgages and loans by paying fixed, so the dealer receives a little
            // more.
            t.side = uniform() < 0.492 ? Side::Pay : Side::Receive;
            const int age =
                static_cast<int>(std::floor(uniform() * 365.0 * std::min(years, 9))) - 90;
            t.start = calendar.following(today - age);
            t.end = t.start.add_months(12 * years);
            // Rates were near 1% before 2022 and near 4% since.
            const double centre = age > 1700 ? 0.011 : age > 1250 ? 0.026 : 0.040;
            t.rate = std::round((centre + 0.0035 * normal()) * 1e5) / 1e5;
            if (years >= 5 && uniform() < 0.12) t.amortisation = 0.5 / years;
        }
        if (t.end <= today + 7) t.end = t.end.add_months(12);
        book.add(std::move(t));
    }
    return book;
}

}  // namespace sbr
