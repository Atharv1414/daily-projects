#include "buildbook/counter.hpp"

#include <algorithm>
#include <functional>
#include <numeric>
#include <stdexcept>
#include <unordered_map>

#include "buildbook/encoder.hpp"

namespace buildbook {

std::uint64_t CountResult::total() const {
    if (!histogram) throw std::logic_error("the count was not finished");
    return std::accumulate(histogram->begin(), histogram->end(), std::uint64_t{0});
}

namespace {

struct KeyHash {
    std::size_t operator()(const std::vector<std::uint32_t>& key) const {
        std::uint64_t h = 0xCBF29CE484222325ULL;
        for (const std::uint32_t k : key) {
            h ^= k;
            h *= 0x100000001B3ULL;
            h ^= h >> 32U;
        }
        return static_cast<std::size_t>(h);
    }
};

struct LimitReached {};

[[nodiscard]] std::uint64_t checked_add(std::uint64_t a, std::uint64_t b) {
    if (a > UINT64_MAX - b) throw std::overflow_error("more solutions than 64 bits can count");
    return a + b;
}
[[nodiscard]] std::uint64_t checked_multiply(std::uint64_t a, std::uint64_t b) {
    if (a != 0 && b > UINT64_MAX / a) {
        throw std::overflow_error("more solutions than 64 bits can count");
    }
    return a * b;
}

// Independent parts: every solution of one goes with every solution of the other.
[[nodiscard]] Histogram combine(const Histogram& a, const Histogram& b) {
    if (a.empty() || b.empty()) return {};
    Histogram out(a.size() + b.size() - 1, 0);
    for (std::size_t i = 0; i < a.size(); ++i) {
        if (a[i] == 0) continue;
        for (std::size_t j = 0; j < b.size(); ++j) {
            if (b[j] != 0) out[i + j] = checked_add(out[i + j], checked_multiply(a[i], b[j]));
        }
    }
    return out;
}

void add_shifted(Histogram& total, const Histogram& part, std::size_t shift) {
    if (part.empty()) return;
    total.resize(std::max(total.size(), part.size() + shift), 0);
    for (std::size_t i = 0; i < part.size(); ++i) {
        total[i + shift] = checked_add(total[i + shift], part[i]);
    }
}

class Counter {
  public:
    Counter(const Cnf& cnf, std::span<const std::int64_t> weights, const CountOptions& options)
        : cnf_(tidy(cnf)),
          options_(options),
          weights_(cnf.vars, 0),
          values_(cnf.vars, Value::Unset),
          occurs_(2 * std::size_t{cnf.vars}),
          satisfied_by_(cnf.clauses.size(), 0),
          unset_(cnf.clauses.size(), 0),
          var_mark_(cnf.vars, 0),
          clause_mark_(cnf.clauses.size(), 0),
          score_(cnf.vars, 0) {
        for (std::size_t v = 0; v < weights.size(); ++v) {
            if (weights[v] < 0) throw std::invalid_argument("weights cannot be negative");
            weights_.at(v) = static_cast<std::size_t>(weights[v]);
        }
        for (std::size_t c = 0; c < cnf_.clauses.size(); ++c) {
            unset_[c] = cnf_.clauses[c].size();
            for (const Lit l : cnf_.clauses[c])
                occurs_[l.code()].push_back(static_cast<std::uint32_t>(c));
        }
    }

    CountResult run() {
        CountResult out;
        try {
            for (const Clause& c : cnf_.clauses) {
                if (c.empty()) {
                    out.histogram = Histogram{};
                    return out;
                }
                if (c.size() == 1) queue_.push_back(c[0]);
            }
            if (settle()) {
                std::vector<Var> open;
                for (Var v = 0; v < cnf_.vars; ++v) {
                    if (values_[v] == Value::Unset) open.push_back(v);
                }
                Histogram all;
                add_shifted(all, count_parts(open), weight_since(0));
                out.histogram = std::move(all);
            } else {
                out.histogram = Histogram{};
            }
        } catch (const LimitReached&) {
            out.histogram.reset();
        }
        out.decisions = decisions_;
        out.cache_hits = hits_;
        return out;
    }

  private:
    // The bookkeeping below counts literals, so none may appear twice in a clause.
    [[nodiscard]] static Cnf tidy(Cnf cnf) {
        for (Clause& c : cnf.clauses) {
            std::ranges::sort(c);
            c.erase(std::ranges::unique(c).begin(), c.end());
        }
        return cnf;
    }

    // Applies every queued literal and whatever follows. False on contradiction. Always leaves the
    // counters consistent with the trail, so undo() works either way.
    [[nodiscard]] bool settle() {
        bool ok = true;
        while (!queue_.empty()) {
            const Lit l = queue_.back();
            queue_.pop_back();
            const Value now = values_[l.var()];
            if (now != Value::Unset) {
                if ((now == Value::True) == l.negated()) ok = false;
                if (!ok) queue_.clear();
                continue;
            }
            values_[l.var()] = l.negated() ? Value::False : Value::True;
            trail_.push_back(l);
            for (const std::uint32_t c : occurs_[l.code()]) ++satisfied_by_[c];
            for (const std::uint32_t c : occurs_[(~l).code()]) {
                --unset_[c];
                if (satisfied_by_[c] != 0 || !ok) continue;
                if (unset_[c] == 0) {
                    ok = false;
                } else if (unset_[c] == 1) {
                    for (const Lit q : cnf_.clauses[c]) {
                        if (values_[q.var()] == Value::Unset) queue_.push_back(q);
                    }
                }
            }
            if (!ok) queue_.clear();
        }
        return ok;
    }

    void undo(std::size_t mark) {
        while (trail_.size() > mark) {
            const Lit l = trail_.back();
            trail_.pop_back();
            values_[l.var()] = Value::Unset;
            for (const std::uint32_t c : occurs_[l.code()]) --satisfied_by_[c];
            for (const std::uint32_t c : occurs_[(~l).code()]) ++unset_[c];
        }
    }

    [[nodiscard]] std::size_t weight_since(std::size_t mark) const {
        std::size_t sum = 0;
        for (std::size_t i = mark; i < trail_.size(); ++i) {
            if (!trail_[i].negated()) sum += weights_[trail_[i].var()];
        }
        return sum;
    }

    // Counts assignments of `vars`, all unset, that satisfy the clauses still open on them.
    [[nodiscard]] Histogram count_parts(const std::vector<Var>& vars) {
        Histogram total{1};
        const std::uint32_t round = ++mark_;
        std::vector<std::vector<Var>> parts;
        std::vector<std::vector<std::uint32_t>> keys;
        for (const Var start : vars) {
            if (var_mark_[start] == round) continue;
            std::vector<Var> part{start};
            std::vector<std::uint32_t> clauses;
            var_mark_[start] = round;
            for (std::size_t i = 0; i < part.size(); ++i) {
                score_[part[i]] = 0;
                for (const bool negated : {false, true}) {
                    for (const std::uint32_t c : occurs_[Lit(part[i], negated).code()]) {
                        if (satisfied_by_[c] != 0) continue;
                        // Short clauses are the ones a decision is most likely to finish off.
                        score_[part[i]] += unset_[c] == 2 ? 4U : 1U;
                        if (clause_mark_[c] == round) continue;
                        clause_mark_[c] = round;
                        clauses.push_back(c);
                        for (const Lit q : cnf_.clauses[c]) {
                            if (values_[q.var()] == Value::Unset && var_mark_[q.var()] != round) {
                                var_mark_[q.var()] = round;
                                part.push_back(q.var());
                            }
                        }
                    }
                }
            }
            if (clauses.empty()) {
                // Nothing constrains this variable any more: it may be on or off.
                Histogram either(weights_[start] + 1, 0);
                either.front() = 1;
                ++either.back();
                total = combine(total, either);
                continue;
            }
            // The open clauses and unset variables pin down the remaining problem exactly.
            std::ranges::sort(part);
            std::ranges::sort(clauses);
            std::vector<std::uint32_t> key(part.begin(), part.end());
            key.push_back(0xFFFFFFFFU);
            key.insert(key.end(), clauses.begin(), clauses.end());
            if (!options_.components && !parts.empty()) {
                parts[0].insert(parts[0].end(), part.begin(), part.end());
                keys[0].insert(keys[0].end(), key.begin(), key.end());
            } else {
                parts.push_back(std::move(part));
                keys.push_back(std::move(key));
            }
        }
        // Smallest part first: if it has no solution the big ones are never opened.
        std::vector<std::size_t> order(parts.size());
        for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
        std::ranges::sort(order, {}, [&](std::size_t i) { return parts[i].size(); });
        std::vector<Var> branch(parts.size());
        for (std::size_t i = 0; i < parts.size(); ++i) {
            branch[i] = *std::ranges::max_element(parts[i], {}, [&](Var v) { return score_[v]; });
        }
        for (const std::size_t i : order) {
            total = combine(total, count_part(parts[i], std::move(keys[i]), branch[i]));
            if (total.empty()) break;
        }
        return total;
    }

    [[nodiscard]] Histogram count_part(const std::vector<Var>& vars, std::vector<std::uint32_t> key,
                                       Var branch) {
        if (options_.cache) {
            const auto known = cache_.find(key);
            if (known != cache_.end()) {
                ++hits_;
                return known->second;
            }
        }
        if (++decisions_ > options_.max_decisions) throw LimitReached{};
        Histogram total;
        for (const bool negated : {false, true}) {
            const std::size_t mark = trail_.size();
            queue_.assign(1, Lit(branch, negated));
            if (settle()) {
                std::vector<Var> open;
                for (const Var v : vars) {
                    if (values_[v] == Value::Unset) open.push_back(v);
                }
                add_shifted(total, count_parts(open), weight_since(mark));
            }
            undo(mark);
        }
        if (options_.cache) cache_.emplace(std::move(key), total);
        return total;
    }

    Cnf cnf_;
    CountOptions options_;
    std::vector<std::size_t> weights_;
    std::vector<Value> values_;
    std::vector<std::vector<std::uint32_t>> occurs_;
    std::vector<std::uint32_t> satisfied_by_;
    std::vector<std::size_t> unset_;
    std::vector<std::uint32_t> var_mark_;
    std::vector<std::uint32_t> clause_mark_;
    std::vector<std::uint32_t> score_;
    std::uint32_t mark_ = 0;
    std::vector<Lit> queue_;
    std::vector<Lit> trail_;
    std::unordered_map<std::vector<std::uint32_t>, Histogram, KeyHash> cache_;
    std::uint64_t decisions_ = 0;
    std::uint64_t hits_ = 0;
};

}  // namespace

CountResult count_models(const Cnf& cnf, std::span<const std::int64_t> weights,
                         const CountOptions& options) {
    return Counter(cnf, weights, options).run();
}

CountResult count_vehicles(const Rulebook& book, Date date, const CountOptions& options) {
    // A mass limit ties every option to every other, which leaves nothing to split. So each limit
    // is first treated as an unknown yes or no. Limits are nested, so with k of them there are only
    // k+1 cases, and in each the histogram shows which vehicles really fall in that band.
    Encoder encoder(book, Encoder::MassLimits::Symbolic);
    for (const RuleId r : book.active_rules(date)) encoder.require(*book.rules[r].condition);
    std::vector<std::int64_t> weights(encoder.cnf().vars, 0);
    for (std::size_t i = 0; i < book.options.size(); ++i) weights[i] = book.options[i].mass_kg;

    const std::vector<std::pair<std::int64_t, Lit>> limits = encoder.mass_limits();
    CountResult out;
    out.histogram = Histogram{};
    for (std::size_t band = 0; band <= limits.size(); ++band) {
        Cnf cnf = encoder.cnf();
        for (std::size_t i = 0; i < limits.size(); ++i) {
            cnf.add({i >= band ? limits[i].second : ~limits[i].second});
        }
        CountResult part = count_models(cnf, weights, options);
        out.decisions += part.decisions;
        out.cache_hits += part.cache_hits;
        if (!part.histogram) return {std::nullopt, out.decisions, out.cache_hits};
        Histogram& h = *part.histogram;
        if (band < limits.size()) {
            h.resize(std::min(h.size(), static_cast<std::size_t>(limits[band].first) + 1));
        }
        if (band > 0) {
            const auto below =
                std::min(h.size(), static_cast<std::size_t>(limits[band - 1].first) + 1);
            std::fill_n(h.begin(), below, 0);
        }
        add_shifted(*out.histogram, h, 0);
    }
    while (!out.histogram->empty() && out.histogram->back() == 0) out.histogram->pop_back();
    return out;
}

}  // namespace buildbook
