#include "buildbook/generator.hpp"

#include <algorithm>
#include <random>
#include <stdexcept>

namespace buildbook {

namespace {

// std::uniform_int_distribution may differ between standard libraries, so the same seed would give
// different rulebooks on GCC and Clang. This does not.
class Dice {
  public:
    explicit Dice(std::uint64_t seed) : engine_(seed) {}
    [[nodiscard]] std::size_t below(std::size_t n) {
        return static_cast<std::size_t>(engine_() % n);
    }
    [[nodiscard]] bool chance(std::size_t percent) { return below(100) < percent; }

  private:
    std::mt19937_64 engine_;
};

[[nodiscard]] std::string numbered(char prefix, std::size_t n, std::size_t width) {
    std::string digits = std::to_string(n);
    while (digits.size() < width) digits.insert(digits.begin(), '0');
    return prefix + digits;
}

}  // namespace

GeneratedBook generate_book(const GeneratorOptions& options) {
    if (options.families < 4) throw std::invalid_argument("a generated rulebook needs 4 families");
    Dice dice(options.seed);
    GeneratedBook out;
    Rulebook& book = out.book;
    book.title = "Generated rulebook, seed " + std::to_string(options.seed);

    std::size_t largest = 0;
    for (std::size_t f = 0; f < options.families; ++f) {
        const std::size_t kind = dice.below(10);
        const Choice choice = kind < 5 ? Choice::One : kind < 8 ? Choice::Optional : Choice::Any;
        const std::size_t size = 2 + dice.below(choice == Choice::Any ? 6 : 10);
        largest = std::max(largest, size);
        const FamilyId id =
            book.add_family(numbered('F', f, 3), "Family " + std::to_string(f), choice);
        for (std::size_t o = 0; o < size; ++o) {
            const std::string code = numbered('F', f, 3) + "_" + std::to_string(o);
            book.add_option(id, code, "Option " + code, static_cast<std::int64_t>(dice.below(40)),
                            static_cast<std::int64_t>(50 * dice.below(60)));
        }
    }

    // The options to be made impossible are kept out of every anchor.
    std::vector<std::uint8_t> doomed(book.options.size(), 0);
    while (out.dead.size() < options.planted_dead) {
        const auto id = static_cast<OptionId>(dice.below(book.options.size()));
        const Family& family = book.families[book.options[id].family];
        const bool lonely =
            std::ranges::any_of(family.options, [&](OptionId o) { return doomed[o] != 0; });
        if (lonely || family.options.size() < 3) continue;
        doomed[id] = 1;
        out.dead.push_back(id);
    }

    // Anchors are complete vehicles that between them use every other option. Rules are only kept
    // if all anchors obey them, so an option that turns out dead was meant to be.
    for (std::size_t a = 0; a < 3 * largest; ++a) {
        Selection s(book.options.size());
        for (const Family& f : book.families) {
            if (f.choice == Choice::Any) {
                for (const OptionId id : f.options) {
                    if (doomed[id] == 0) s.set(id, dice.chance(40) || a % f.options.size() == 0);
                }
                continue;
            }
            const std::size_t slot =
                a < largest
                    ? a
                    : dice.below(f.options.size() + (f.choice == Choice::Optional ? 1U : 0U));
            if (slot >= f.options.size() && f.choice == Choice::Optional && a >= largest) continue;
            OptionId pick = f.options[slot % f.options.size()];
            while (doomed[pick] != 0) pick = f.options[dice.below(f.options.size())];
            s.set(pick);
        }
        out.anchors.push_back(std::move(s));
    }

    const auto random_live = [&] {
        while (true) {
            const auto id = static_cast<OptionId>(dice.below(book.options.size()));
            if (doomed[id] == 0) return id;
        }
    };
    const auto obeyed = [&](const Expr& e) {
        return std::ranges::all_of(out.anchors,
                                   [&](const Selection& s) { return holds(book, e, s); });
    };
    const auto add_rule = [&](ExprPtr e, std::string reason) {
        const auto id = static_cast<RuleId>(book.rules.size());
        book.rules.push_back({numbered('R', id, 4), std::move(reason), std::move(e), {}, {}});
        return id;
    };
    std::int64_t heaviest = 0;
    for (const Selection& s : out.anchors) heaviest = std::max(heaviest, mass_of(book, s));
    add_rule(Expr::mass_at_most(heaviest), "Payload limit");

    const std::size_t planted = 3 * options.planted_dead + options.planted_redundant;
    const std::size_t ordinary = options.rules > planted + 1 ? options.rules - planted - 1 : 0;
    std::vector<RuleId> implications;
    while (book.rules.size() < ordinary + 1) {
        const OptionId a = random_live();
        const OptionId b = random_live();
        if (book.options[a].family == book.options[b].family) continue;
        ExprPtr e;
        std::string reason;
        const bool needs = dice.chance(45);
        if (needs) {
            // "a needs one of these": take the choices the anchors with a actually made.
            std::vector<ExprPtr> any;
            for (const OptionId o : book.families[book.options[b].family].options) {
                const bool used = std::ranges::any_of(
                    out.anchors, [&](const Selection& s) { return s.has(a) && s.has(o); });
                if (used) any.push_back(Expr::pick(o));
            }
            if (any.empty()) continue;
            e = Expr::combine(
                Expr::Kind::Implies,
                {Expr::pick(a), any.size() == 1 ? any[0] : Expr::combine(Expr::Kind::Or, any)});
            reason = "Needs a matching part";
        } else if (dice.chance(80)) {
            e = Expr::negate(Expr::combine(Expr::Kind::And, {Expr::pick(a), Expr::pick(b)}));
            reason = "Do not fit together";
        } else {
            const OptionId c = random_live();
            const OptionId d = random_live();
            e = Expr::at_most(2, {Expr::pick(a), Expr::pick(b), Expr::pick(c), Expr::pick(d)});
            reason = "Shared mounting points";
        }
        if (!obeyed(*e)) continue;
        const RuleId id = add_rule(std::move(e), std::move(reason));
        if (needs) implications.push_back(id);
    }

    // A dead option: it needs x, x needs y, and it cannot go with y. No single rule looks wrong.
    for (const OptionId d : out.dead) {
        OptionId x = 0;
        OptionId y = 0;
        do {
            x = random_live();
            y = random_live();
        } while (book.options[x].family == book.options[d].family ||
                 book.options[y].family == book.options[d].family ||
                 book.options[x].family == book.options[y].family);
        const ExprPtr both = Expr::combine(Expr::Kind::And, {Expr::pick(d), Expr::pick(x)});
        add_rule(Expr::combine(Expr::Kind::Implies, {Expr::pick(d), Expr::pick(x)}),
                 "Planted: needs x");
        add_rule(Expr::combine(Expr::Kind::Implies, {both, Expr::pick(y)}),
                 "Planted: x then needs y");
        add_rule(Expr::negate(Expr::combine(Expr::Kind::And, {Expr::pick(d), Expr::pick(y)})),
                 "Planted: clashes with y");
    }
    // A redundant rule: an existing "a needs b or c" said again with an extra way out.
    for (std::size_t i = 0; i < options.planted_redundant && !implications.empty(); ++i) {
        const Expr& original = *book.rules[implications[dice.below(implications.size())]].condition;
        const ExprPtr looser = Expr::combine(
            Expr::Kind::Implies,
            {original.children[0],
             Expr::combine(Expr::Kind::Or, {original.children[1], Expr::pick(random_live())})});
        out.redundant.push_back(add_rule(looser, "Planted: already implied"));
    }
    return out;
}

std::vector<Selection> generate_orders(const Rulebook& book, const std::vector<Selection>& anchors,
                                       std::size_t count, std::uint64_t seed) {
    if (anchors.empty()) throw std::invalid_argument("orders need at least one buildable vehicle");
    Dice dice(seed);
    std::vector<Selection> orders;
    orders.reserve(count);
    for (std::size_t i = 0; i < count; ++i) {
        Selection s = anchors[dice.below(anchors.size())];
        const std::size_t edits = dice.below(4);
        for (std::size_t e = 0; e < edits; ++e) {
            const Family& f = book.families[dice.below(book.families.size())];
            const OptionId pick = f.options[dice.below(f.options.size())];
            if (f.choice == Choice::Any) {
                s.set(pick, !s.has(pick));
                continue;
            }
            for (const OptionId id : f.options) s.set(id, false);
            if (f.choice == Choice::One || dice.chance(70)) s.set(pick);
        }
        orders.push_back(std::move(s));
    }
    return orders;
}

}  // namespace buildbook
