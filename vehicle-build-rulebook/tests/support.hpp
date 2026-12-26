#pragma once
// Small rulebooks and slow, obvious answers to compare the fast ones with.

#include <random>
#include <string>
#include <vector>

#include "buildbook/literal.hpp"
#include "buildbook/rulebook.hpp"

namespace buildbook::testing {

inline const Date kDay{std::chrono::year(2027), std::chrono::January, std::chrono::day(15)};

// Every assignment that satisfies the formula. Only for a handful of variables.
inline std::vector<std::uint32_t> all_models(const Cnf& cnf) {
    std::vector<std::uint32_t> models;
    for (std::uint32_t bits = 0; bits < (1U << cnf.vars); ++bits) {
        bool ok = true;
        for (const Clause& c : cnf.clauses) {
            bool any = false;
            for (const Lit l : c) any = any || (((bits >> l.var()) & 1U) != 0) != l.negated();
            ok = ok && any;
        }
        if (ok) models.push_back(bits);
    }
    return models;
}

// Every vehicle the rules allow, by trying all of them against the direct evaluator.
inline std::vector<Selection> all_vehicles(const Rulebook& book, Date date) {
    const std::vector<RuleId> rules = book.active_rules(date);
    std::vector<Selection> out;
    for (std::uint32_t bits = 0; bits < (1U << book.options.size()); ++bits) {
        Selection s(book.options.size());
        for (std::size_t i = 0; i < book.options.size(); ++i) {
            s.set(static_cast<OptionId>(i), ((bits >> i) & 1U) != 0);
        }
        if (broken_families(book, s).empty() && broken_rules(book, s, rules).empty())
            out.push_back(s);
    }
    return out;
}

inline ExprPtr random_expr(std::mt19937_64& engine, std::size_t options, int depth) {
    const auto below = [&](std::size_t n) { return static_cast<std::size_t>(engine() % n); };
    if (depth == 0 || below(5) == 0) {
        if (below(12) == 0) return Expr::mass_at_most(static_cast<std::int64_t>(10 + below(50)));
        return Expr::pick(static_cast<OptionId>(below(options)));
    }
    std::vector<ExprPtr> children;
    const std::size_t kind = below(6);
    const std::size_t count = kind == 0 ? 1 : (kind == 3 || kind == 4) ? 2 : 2 + below(3);
    for (std::size_t i = 0; i < count; ++i)
        children.push_back(random_expr(engine, options, depth - 1));
    switch (kind) {
        case 0:
            return Expr::negate(children[0]);
        case 1:
            return Expr::combine(Expr::Kind::And, std::move(children));
        case 2:
            return Expr::combine(Expr::Kind::Or, std::move(children));
        case 3:
            return Expr::combine(Expr::Kind::Implies, std::move(children));
        case 4:
            return Expr::combine(Expr::Kind::Iff, std::move(children));
        default:
            return Expr::at_most(static_cast<std::int64_t>(below(count + 1)), std::move(children));
    }
}

// Twelve options in five families of mixed kinds, with random masses and random rules.
inline Rulebook random_book(std::uint64_t seed, std::size_t rules) {
    std::mt19937_64 engine(seed);
    Rulebook book;
    book.title = "Random";
    const Choice kinds[] = {Choice::One, Choice::Optional, Choice::One, Choice::Any,
                            Choice::Optional};
    const std::size_t sizes[] = {3, 2, 2, 3, 2};
    for (std::size_t f = 0; f < 5; ++f) {
        const FamilyId id = book.add_family("F" + std::to_string(f), "Family", kinds[f]);
        for (std::size_t o = 0; o < sizes[f]; ++o) {
            book.add_option(id, "F" + std::to_string(f) + "_" + std::to_string(o), "Option",
                            static_cast<std::int64_t>(engine() % 20));
        }
    }
    for (std::size_t r = 0; r < rules; ++r) {
        book.rules.push_back({"R" + std::to_string(r),
                              "random",
                              random_expr(engine, book.options.size(), 3),
                              {},
                              {}});
    }
    return book;
}

}  // namespace buildbook::testing
