#include "buildbook/rulebook.hpp"

#include <algorithm>
#include <charconv>
#include <cstdio>
#include <stdexcept>

namespace buildbook {

std::optional<Date> parse_date(std::string_view iso) {
    if (iso.size() != 10 || iso[4] != '-' || iso[7] != '-') return std::nullopt;
    const auto number = [&](std::size_t at, std::size_t length) -> std::optional<unsigned> {
        unsigned value = 0;
        const char* begin = iso.data() + at;
        const auto [end, error] = std::from_chars(begin, begin + length, value);
        if (error != std::errc{} || end != begin + length) return std::nullopt;
        return value;
    };
    const auto y = number(0, 4);
    const auto m = number(5, 2);
    const auto d = number(8, 2);
    if (!y || !m || !d) return std::nullopt;
    const Date date{std::chrono::year(static_cast<int>(*y)), std::chrono::month(*m),
                    std::chrono::day(*d)};
    return date.ok() ? std::optional(date) : std::nullopt;
}

std::string to_string(Date date) {
    char text[32];
    std::snprintf(text, sizeof text, "%04d-%02u-%02u", static_cast<int>(date.year()),
                  static_cast<unsigned>(date.month()), static_cast<unsigned>(date.day()));
    return text;
}

ExprPtr Expr::pick(OptionId id) {
    auto e = std::make_shared<Expr>();
    e->kind = Kind::Option;
    e->option = id;
    return e;
}
ExprPtr Expr::negate(ExprPtr inner) { return combine(Kind::Not, {std::move(inner)}); }
ExprPtr Expr::combine(Kind kind, std::vector<ExprPtr> children) {
    auto e = std::make_shared<Expr>();
    e->kind = kind;
    e->children = std::move(children);
    return e;
}
ExprPtr Expr::at_most(std::int64_t limit, std::vector<ExprPtr> children) {
    auto e = std::make_shared<Expr>();
    e->kind = Kind::AtMost;
    e->children = std::move(children);
    e->limit = limit;
    return e;
}
ExprPtr Expr::mass_at_most(std::int64_t kg) {
    auto e = std::make_shared<Expr>();
    e->kind = Kind::MassAtMost;
    e->limit = kg;
    return e;
}

FamilyId Rulebook::add_family(std::string code, std::string name, Choice choice) {
    families.push_back({std::move(code), std::move(name), choice, {}});
    return static_cast<FamilyId>(families.size() - 1);
}

OptionId Rulebook::add_option(FamilyId family, std::string code, std::string name,
                              std::int64_t mass_kg, std::int64_t price_gbp) {
    const auto id = static_cast<OptionId>(options.size());
    if (!by_code_.emplace(code, id).second) {
        throw std::invalid_argument("option " + code + " is defined twice");
    }
    options.push_back({std::move(code), std::move(name), mass_kg, price_gbp, family});
    families.at(family).options.push_back(id);
    return id;
}

std::optional<OptionId> Rulebook::find_option(std::string_view code) const {
    const auto it = by_code_.find(std::string(code));
    return it == by_code_.end() ? std::nullopt : std::optional(it->second);
}

std::vector<RuleId> Rulebook::active_rules(Date date) const {
    std::vector<RuleId> ids;
    for (std::size_t i = 0; i < rules.size(); ++i) {
        if (rules[i].active_on(date)) ids.push_back(static_cast<RuleId>(i));
    }
    return ids;
}

std::string Rulebook::to_text(const Expr& e) const {
    const auto join = [&](std::string_view separator) {
        std::string out = "(";
        for (std::size_t i = 0; i < e.children.size(); ++i) {
            if (i > 0) out += separator;
            out += to_text(*e.children[i]);
        }
        return out + ")";
    };
    switch (e.kind) {
        case Expr::Kind::Option:
            return options[e.option].code;
        case Expr::Kind::Not:
            return "!" + to_text(*e.children[0]);
        case Expr::Kind::And:
            return join(" & ");
        case Expr::Kind::Or:
            return join(" | ");
        case Expr::Kind::Implies:
            return join(" -> ");
        case Expr::Kind::Iff:
            return join(" <-> ");
        case Expr::Kind::AtMost:
            return "atmost " + std::to_string(e.limit) + " " + join(", ");
        case Expr::Kind::MassAtMost:
            return "mass <= " + std::to_string(e.limit);
    }
    return {};
}

std::string Rulebook::to_text() const {
    std::string out = "rulebook \"" + title + "\"\n";
    for (const Family& f : families) {
        const char* choice = f.choice == Choice::One        ? "one"
                             : f.choice == Choice::Optional ? "optional"
                                                            : "any";
        out += "\nfamily " + f.code + " \"" + f.name + "\" " + choice + " {\n";
        for (const OptionId id : f.options) {
            const Option& o = options[id];
            out += "  " + o.code + " \"" + o.name + "\"";
            if (o.mass_kg != 0) out += " mass " + std::to_string(o.mass_kg);
            if (o.price_gbp != 0) out += " price " + std::to_string(o.price_gbp);
            out += "\n";
        }
        out += "}\n";
    }
    out += "\n";
    for (const Rule& r : rules) {
        out += "rule " + r.code + " \"" + r.reason + "\": " + to_text(*r.condition);
        if (r.from) out += " from " + to_string(*r.from);
        if (r.until) out += " until " + to_string(*r.until);
        out += ";\n";
    }
    return out;
}

std::vector<OptionId> Selection::ids() const {
    std::vector<OptionId> out;
    for (std::size_t i = 0; i < picked_.size(); ++i) {
        if (picked_[i] != 0) out.push_back(static_cast<OptionId>(i));
    }
    return out;
}

bool holds(const Rulebook& book, const Expr& e, const Selection& s) {
    const auto child = [&](const ExprPtr& c) { return holds(book, *c, s); };
    switch (e.kind) {
        case Expr::Kind::Option:
            return s.has(e.option);
        case Expr::Kind::Not:
            return !child(e.children[0]);
        case Expr::Kind::And:
            return std::ranges::all_of(e.children, child);
        case Expr::Kind::Or:
            return std::ranges::any_of(e.children, child);
        case Expr::Kind::Implies:
            return !child(e.children[0]) || child(e.children[1]);
        case Expr::Kind::Iff:
            return child(e.children[0]) == child(e.children[1]);
        case Expr::Kind::AtMost:
            return std::ranges::count_if(e.children, child) <= e.limit;
        case Expr::Kind::MassAtMost:
            return mass_of(book, s) <= e.limit;
    }
    return false;
}

std::vector<FamilyId> broken_families(const Rulebook& book, const Selection& s) {
    std::vector<FamilyId> broken;
    for (std::size_t f = 0; f < book.families.size(); ++f) {
        const Family& family = book.families[f];
        if (family.choice == Choice::Any) continue;
        const auto picked =
            std::ranges::count_if(family.options, [&](OptionId id) { return s.has(id); });
        if (picked > 1 || (picked == 0 && family.choice == Choice::One)) {
            broken.push_back(static_cast<FamilyId>(f));
        }
    }
    return broken;
}

std::vector<RuleId> broken_rules(const Rulebook& book, const Selection& s,
                                 const std::vector<RuleId>& rules) {
    std::vector<RuleId> broken;
    for (const RuleId r : rules) {
        if (!holds(book, *book.rules[r].condition, s)) broken.push_back(r);
    }
    return broken;
}

std::int64_t mass_of(const Rulebook& book, const Selection& s) {
    std::int64_t total = 0;
    for (std::size_t i = 0; i < book.options.size(); ++i) {
        if (s.has(static_cast<OptionId>(i))) total += book.options[i].mass_kg;
    }
    return total;
}

std::int64_t price_of(const Rulebook& book, const Selection& s) {
    std::int64_t total = 0;
    for (std::size_t i = 0; i < book.options.size(); ++i) {
        if (s.has(static_cast<OptionId>(i))) total += book.options[i].price_gbp;
    }
    return total;
}

}  // namespace buildbook
