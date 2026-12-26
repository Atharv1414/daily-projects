#include "buildbook/report.hpp"

#include <algorithm>

namespace buildbook {

namespace {

[[nodiscard]] std::string label(const Rulebook& book, OptionId id) {
    return book.options[id].code + " (" + book.options[id].name + ")";
}

[[nodiscard]] std::string list_codes(const Rulebook& book, const Selection& s) {
    std::string out;
    for (const OptionId id : s.ids()) out += (out.empty() ? "" : " ") + book.options[id].code;
    return out;
}

[[nodiscard]] std::string pounds(std::int64_t amount) {
    return "£" + grouped(std::to_string(std::abs(amount)));
}

void print_rule(std::ostream& out, const Rulebook& book, RuleId id, std::string_view indent) {
    const Rule& r = book.rules[id];
    out << indent << r.code << "  " << r.reason << "\n"
        << indent << "     " << book.to_text(*r.condition) << "\n";
}

}  // namespace

std::string grouped(std::string digits) {
    for (std::size_t i = digits.size(); i > 3; i -= 3) digits.insert(i - 3, ",");
    return digits;
}

void print_conflict(std::ostream& out, const Rulebook& book, const Conflict& conflict,
                    std::string_view indent) {
    for (const OptionId id : conflict.picked) out << indent << "with " << label(book, id) << "\n";
    for (const OptionId id : conflict.refused)
        out << indent << "without " << label(book, id) << "\n";
    for (const RuleId id : conflict.rules) print_rule(out, book, id, indent);
}

void print_order(std::ostream& out, Analyser& analyser, const Selection& order) {
    const Rulebook& book = analyser.book();
    out << "Order: " << list_codes(book, order) << "\n";
    const auto families = broken_families(book, order);
    const auto rules = broken_rules(book, order, analyser.rules());
    if (families.empty() && rules.empty()) {
        out << "BUILDABLE  " << mass_of(book, order) << " kg of options, "
            << pounds(price_of(book, order)) << "\n";
        return;
    }
    out << "NOT BUILDABLE\n";
    for (const FamilyId f : families) {
        out << "  " << book.families[f].name
            << (book.families[f].choice == Choice::One ? ": pick exactly one\n"
                                                       : ": pick one at most\n");
    }
    for (const RuleId r : rules) print_rule(out, book, r, "  ");
    const auto fix = analyser.repair(order);
    if (!fix) {
        out << "No fix exists: the rulebook allows no vehicle at all on this date.\n";
        return;
    }
    out << "\nFewest changes that make it buildable (" << fix->changes.size() << "):\n";
    for (const Change& c : fix->changes) {
        out << "  " << book.families[c.family].name << ": ";
        if (c.remove && c.add) {
            out << label(book, *c.remove) << " -> " << label(book, *c.add);
        } else if (c.add) {
            out << "add " << label(book, *c.add);
        } else {
            out << "remove " << label(book, *c.remove);
        }
        out << "\n";
    }
    const std::int64_t price = price_of(book, fix->build) - price_of(book, order);
    out << "  " << mass_of(book, fix->build) << " kg of options (was " << mass_of(book, order)
        << "), price " << (price < 0 ? "down " : "up ") << pounds(price) << "\n";
}

void print_guide(std::ostream& out, Analyser& analyser, const Selection& picks) {
    const Rulebook& book = analyser.book();
    const std::vector<OptionId> ids = picks.ids();
    const std::vector<Status> status = analyser.guide(ids);
    if (status.empty()) {
        out << "These cannot be combined:\n";
        if (const auto why = analyser.why_impossible(ids)) print_conflict(out, book, *why, "  ");
        return;
    }
    for (const Family& f : book.families) {
        out << f.name << "\n";
        for (const OptionId id : f.options) {
            const char* mark = picks.has(id)                   ? "picked "
                               : status[id] == Status::Fixed   ? "MUST   "
                               : status[id] == Status::Blocked ? "no     "
                                                               : "open   ";
            out << "  " << mark << label(book, id);
            if (status[id] == Status::Blocked) {
                std::vector<OptionId> with = ids;
                with.push_back(id);
                std::string because;
                bool rules = false;
                if (const auto why = analyser.why_impossible(with)) {
                    for (const OptionId p : why->picked) {
                        if (p != id) because += " " + book.options[p].code;
                    }
                    for (const RuleId r : why->rules) because += " " + book.rules[r].code;
                    rules = !why->rules.empty();
                }
                if (rules) out << "  <-" << because;
            }
            out << "\n";
        }
    }
}

bool print_health(std::ostream& out, Analyser& analyser, Date date, bool prove) {
    const Rulebook& book = analyser.book();
    out << book.title << " on " << to_string(date) << ": " << book.families.size() << " families, "
        << book.options.size() << " options, " << analyser.rules().size() << " rules in force\n";
    const Health h = analyser.health();
    std::size_t proved = 0;
    std::size_t to_prove = 0;
    const auto certify = [&](const Conflict& c) {
        if (!prove) return;
        ++to_prove;
        if (analyser.certify(c).valid) ++proved;
    };
    if (h.nothing_buildable) {
        out << "\nNOTHING CAN BE BUILT. These rules contradict each other:\n";
        print_conflict(out, book, *h.nothing_buildable, "  ");
        certify(*h.nothing_buildable);
    }
    out << "\nOptions nobody can order: " << h.dead.size() << "\n";
    for (const DeadOption& d : h.dead) {
        out << "  " << label(book, d.option) << "\n";
        for (const RuleId r : d.why.rules) print_rule(out, book, r, "      ");
        certify(d.why);
    }
    out << "\nOptions on every vehicle: " << h.always_fitted.size() << "\n";
    for (const OptionId id : h.always_fitted) out << "  " << label(book, id) << "\n";
    out << "\nRules that change nothing: " << h.redundant.size() << "\n";
    for (const RedundantRule& r : h.redundant) {
        out << "  " << book.rules[r.rule].code << "  " << book.rules[r.rule].reason << "\n"
            << "       already follows from";
        if (r.implied_by.empty()) out << " the option families alone";
        for (const RuleId by : r.implied_by) out << " " << book.rules[by].code;
        out << "\n";
    }
    if (prove && to_prove > 0) {
        out << "\nProofs confirmed by the independent checker: " << proved << " of " << to_prove
            << "\n";
    }
    return !h.nothing_buildable && h.dead.empty() && proved == to_prove;
}

void print_changes(std::ostream& out, const Rulebook& book, Date before, Date after) {
    out << "What changes between " << to_string(before) << " and " << to_string(after) << "\n";
    const std::vector<RuleEffect> effects = compare_dates(book, before, after);
    if (effects.empty()) out << "  No rule starts or stops.\n";
    for (const RuleEffect& e : effects) {
        const Rule& r = book.rules[e.rule];
        out << "\n  " << r.code << (e.starts ? " starts" : " ends") << ": " << r.reason << "\n";
        if (!e.example) {
            out << "    No vehicle is affected: the other rules already say this.\n";
            continue;
        }
        out << (e.starts ? "    No longer buildable, for example: "
                         : "    Buildable from then on, for example: ")
            << list_codes(book, *e.example) << "\n";
    }
    Analyser then(book, after);
    Analyser now(book, before);
    const std::vector<Status> was = now.guide({});
    const std::vector<Status> will = then.guide({});
    if (will.empty()) {
        out << "\n  Nothing can be built after the change.\n";
        return;
    }
    if (was.empty()) return;
    for (std::size_t i = 0; i < will.size(); ++i) {
        const auto id = static_cast<OptionId>(i);
        if (will[i] == Status::Blocked && was[i] != Status::Blocked) {
            out << "\n  Can no longer be ordered at all: " << label(book, id) << "\n";
        }
        if (will[i] != Status::Blocked && was[i] == Status::Blocked) {
            out << "\n  Can be ordered for the first time: " << label(book, id) << "\n";
        }
    }
}

}  // namespace buildbook
