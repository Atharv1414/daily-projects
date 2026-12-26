#include "buildbook/encoder.hpp"

#include <algorithm>
#include <functional>
#include <limits>
#include <optional>

namespace buildbook {

Encoder::Encoder(const Rulebook& book, MassLimits mode) : book_(book), mode_(mode) {
    cnf_.vars = static_cast<std::uint32_t>(book.options.size());
    true_ = Lit(cnf_.new_var());
    cnf_.add({true_});
    for (const Family& f : book.families) {
        if (f.choice == Choice::Any) continue;
        for (std::size_t i = 0; i < f.options.size(); ++i) {
            for (std::size_t j = i + 1; j < f.options.size(); ++j) {
                cnf_.add({~option(f.options[i]), ~option(f.options[j])});
            }
        }
        if (f.choice == Choice::One) {
            Clause some;
            for (const OptionId id : f.options) some.push_back(option(id));
            cnf_.add(std::move(some));
        }
    }
}

Lit Encoder::constant(bool value) { return value ? true_ : ~true_; }

Lit Encoder::all_of(std::vector<Lit> parts) {
    if (parts.size() == 1) return parts[0];
    const Lit out(cnf_.new_var());
    Clause back{out};
    for (const Lit p : parts) {
        cnf_.add({~out, p});
        back.push_back(~p);
    }
    cnf_.add(std::move(back));
    return out;
}

Lit Encoder::any_of(std::vector<Lit> parts) {
    for (Lit& p : parts) p = ~p;
    return ~all_of(std::move(parts));
}

Lit Encoder::define(const Expr& e, Meaning meaning) {
    std::vector<Lit> parts;
    parts.reserve(e.children.size());
    for (const ExprPtr& c : e.children) parts.push_back(define(*c));
    switch (e.kind) {
        case Expr::Kind::Option:
            return option(e.option);
        case Expr::Kind::Not:
            return ~parts[0];
        case Expr::Kind::And:
            return all_of(std::move(parts));
        case Expr::Kind::Or:
            return any_of(std::move(parts));
        case Expr::Kind::Implies:
            return any_of({~parts[0], parts[1]});
        case Expr::Kind::Iff: {
            const Lit out(cnf_.new_var());
            const Lit a = parts[0];
            const Lit b = parts[1];
            cnf_.add({~out, ~a, b});
            cnf_.add({~out, a, ~b});
            cnf_.add({out, a, b});
            cnf_.add({out, ~a, ~b});
            return out;
        }
        case Expr::Kind::AtMost:
            return at_most(parts, e.limit, meaning);
        case Expr::Kind::MassAtMost: {
            const bool symbolic = mode_ == MassLimits::Symbolic;
            auto& limits =
                symbolic || meaning == Meaning::Exact ? mass_limits_ : implied_mass_limits_;
            const auto known = limits.find(e.limit);
            if (known != limits.end()) return known->second;
            if (symbolic) {
                return limits.emplace(e.limit, Lit(cnf_.new_var())).first->second;
            }
            std::vector<Layer> layers;
            for (const Family& f : book_.families) {
                Layer shared;
                shared.may_skip = f.choice != Choice::One;
                bool weighs = false;
                for (const OptionId id : f.options) {
                    const std::int64_t kg = book_.options[id].mass_kg;
                    weighs = weighs || kg != 0;
                    if (f.choice == Choice::Any) {
                        if (kg != 0) layers.push_back({{option(id)}, {kg}, true});
                    } else {
                        shared.picks.push_back(option(id));
                        shared.weights.push_back(kg);
                    }
                }
                if (f.choice != Choice::Any && weighs) layers.push_back(std::move(shared));
            }
            const Lit out = sum_at_most(layers, e.limit, meaning);
            limits.emplace(e.limit, out);
            return out;
        }
    }
    return true_;
}

void Encoder::require(const Expr& e) {
    switch (e.kind) {
        case Expr::Kind::And:
            for (const ExprPtr& c : e.children) require(*c);
            return;
        case Expr::Kind::Or: {
            Clause c;
            for (const ExprPtr& child : e.children) c.push_back(define(*child, Meaning::Implied));
            cnf_.add(std::move(c));
            return;
        }
        case Expr::Kind::Implies: {
            const Expr& then = *e.children[1];
            const Lit when = define(*e.children[0]);
            if (then.kind == Expr::Kind::And) {
                for (const ExprPtr& c : then.children) {
                    cnf_.add({~when, define(*c, Meaning::Implied)});
                }
            } else if (then.kind == Expr::Kind::Or) {
                Clause c{~when};
                for (const ExprPtr& child : then.children)
                    c.push_back(define(*child, Meaning::Implied));
                cnf_.add(std::move(c));
            } else {
                cnf_.add({~when, define(then, Meaning::Implied)});
            }
            return;
        }
        default:
            cnf_.add({define(e, Meaning::Implied)});
    }
}

Lit Encoder::at_most(std::span<const Lit> inputs, std::int64_t limit, Meaning meaning) {
    std::vector<Layer> layers;
    layers.reserve(inputs.size());
    for (const Lit l : inputs) layers.push_back({{l}, {1}, true});
    return sum_at_most(layers, limit, meaning);
}

// Builds a reduced decision diagram over whole families at a time. Two budgets that allow the same
// choices from here on share a node, which is what keeps a 60-family mass limit small.
Lit Encoder::sum_at_most(const std::vector<Layer>& layers, std::int64_t limit, Meaning meaning) {
    // Counting needs every helper variable to have one possible value for each vehicle.
    const bool exact = meaning == Meaning::Exact || mode_ == MassLimits::Symbolic;
    constexpr std::int64_t kInfinity = std::numeric_limits<std::int64_t>::max() / 4;
    const std::size_t n = layers.size();
    std::vector<std::int64_t> least(n + 1, 0);
    std::vector<std::int64_t> most(n + 1, 0);
    for (std::size_t i = n; i-- > 0;) {
        const auto [low, high] = std::ranges::minmax(layers[i].weights);
        least[i] = least[i + 1] + (layers[i].may_skip ? std::min<std::int64_t>(0, low) : low);
        most[i] = most[i + 1] + (layers[i].may_skip ? std::max<std::int64_t>(0, high) : high);
    }
    // For each layer: the nodes built so far, keyed by the highest budget they stand for.
    std::vector<std::map<std::int64_t, Node>> built(n + 1);

    const std::function<Node(std::size_t, std::int64_t)> build = [&](std::size_t i,
                                                                     std::int64_t budget) -> Node {
        if (budget >= most[i]) return {constant(true), most[i], kInfinity};
        if (budget < least[i]) return {constant(false), -kInfinity, least[i] - 1};
        const auto known = built[i].lower_bound(budget);
        if (known != built[i].end() && known->second.low <= budget) return known->second;

        const Layer& layer = layers[i];
        std::int64_t low = -kInfinity;
        std::int64_t high = kInfinity;
        std::vector<Lit> next;
        for (const std::int64_t w : layer.weights) {
            const Node child = build(i + 1, budget - w);
            low = std::max(low, child.low + w);
            high = std::min(high, child.high + w);
            next.push_back(child.lit);
        }
        std::optional<Lit> skip;
        if (layer.may_skip) {
            const Node child = build(i + 1, budget);
            low = std::max(low, child.low);
            high = std::min(high, child.high);
            skip = child.lit;
        }
        const bool all_same = std::ranges::all_of(next, [&](Lit l) { return l == next[0]; }) &&
                              (!skip || *skip == next[0]);
        Node node{next[0], low, high};
        if (!all_same) {
            node.lit = Lit(cnf_.new_var());
            for (std::size_t k = 0; k < next.size(); ++k) {
                cnf_.add({~node.lit, ~layer.picks[k], next[k]});
                if (exact) cnf_.add({node.lit, ~layer.picks[k], ~next[k]});
            }
            if (skip) {
                // Skipping leaves the most budget, so whatever is picked, a node that holds needs
                // its skip branch to hold as well. One short clause covers "none picked" and more.
                cnf_.add({~node.lit, *skip});
                if (exact) {
                    Clause back = layer.picks;
                    back.insert(back.end(), {node.lit, ~*skip});
                    cnf_.add(std::move(back));
                }
            }
        }
        built[i].emplace(high, node);
        return node;
    };
    return build(0, limit).lit;
}

}  // namespace buildbook
