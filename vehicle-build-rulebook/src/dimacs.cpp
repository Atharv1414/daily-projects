#include "buildbook/dimacs.hpp"

#include <algorithm>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>

namespace buildbook {

Cnf parse_dimacs(std::string_view text) {
    Cnf cnf;
    std::istringstream in{std::string(text)};
    std::string line;
    std::size_t promised = 0;
    bool header = false;
    Clause clause;
    while (std::getline(in, line)) {
        if (line.empty() || line[0] == 'c') continue;
        if (line[0] == '%') break;  // some published files end with this
        std::istringstream words(line);
        if (line[0] == 'p') {
            std::string p;
            std::string format;
            if (!(words >> p >> format >> cnf.vars >> promised) || format != "cnf") {
                throw std::invalid_argument("bad header: " + line);
            }
            header = true;
            continue;
        }
        if (!header) throw std::invalid_argument("clauses before the 'p cnf' header");
        int value = 0;
        while (words >> value) {
            if (value == 0) {
                cnf.add(std::move(clause));
                clause = {};
                continue;
            }
            const Lit l = Lit::from_dimacs(value);
            if (l.var() >= cnf.vars) {
                throw std::invalid_argument("variable " + std::to_string(value) +
                                            " is beyond the header's count");
            }
            clause.push_back(l);
        }
        if (!words.eof()) throw std::invalid_argument("not a number in: " + line);
    }
    if (!header) throw std::invalid_argument("no 'p cnf' header");
    if (!clause.empty()) throw std::invalid_argument("the last clause has no closing 0");
    if (cnf.clauses.size() != promised) {
        throw std::invalid_argument("the header promises " + std::to_string(promised) +
                                    " clauses, the file has " + std::to_string(cnf.clauses.size()));
    }
    return cnf;
}

Cnf random_3sat(std::uint32_t vars, std::size_t clauses, std::uint64_t seed) {
    if (vars < 3) throw std::invalid_argument("random 3-SAT needs at least 3 variables");
    std::mt19937_64 engine(seed);
    Cnf cnf;
    cnf.vars = vars;
    while (cnf.clauses.size() < clauses) {
        Clause c;
        while (c.size() < 3) {
            const Var v = static_cast<Var>(engine() % vars);
            if (std::ranges::any_of(c, [&](Lit l) { return l.var() == v; })) continue;
            c.emplace_back(v, engine() % 2 == 0);
        }
        cnf.add(std::move(c));
    }
    return cnf;
}

Cnf pigeonhole(std::uint32_t holes) {
    Cnf cnf;
    const std::uint32_t pigeons = holes + 1;
    cnf.vars = pigeons * holes;
    const auto in_hole = [&](std::uint32_t p, std::uint32_t h) { return Lit(p * holes + h); };
    for (std::uint32_t p = 0; p < pigeons; ++p) {
        Clause somewhere;
        for (std::uint32_t h = 0; h < holes; ++h) somewhere.push_back(in_hole(p, h));
        cnf.add(std::move(somewhere));
    }
    for (std::uint32_t h = 0; h < holes; ++h) {
        for (std::uint32_t p = 0; p < pigeons; ++p) {
            for (std::uint32_t q = p + 1; q < pigeons; ++q) {
                cnf.add({~in_hole(p, h), ~in_hole(q, h)});
            }
        }
    }
    return cnf;
}

namespace {

class Dpll {
  public:
    Dpll(const Cnf& cnf, std::uint64_t limit)
        : cnf_(cnf),
          limit_(limit),
          values_(cnf.vars, Value::Unset),
          occurs_(2 * std::size_t{cnf.vars}) {
        for (std::size_t c = 0; c < cnf.clauses.size(); ++c) {
            for (const Lit l : cnf.clauses[c]) occurs_[l.code()].push_back(c);
        }
        order_.resize(cnf.vars);
        for (Var v = 0; v < cnf.vars; ++v) order_[v] = v;
        // Most constrained variable first: a fair, fixed order.
        std::ranges::stable_sort(order_, std::ranges::greater{}, [&](Var v) {
            return occurs_[Lit(v).code()].size() + occurs_[Lit(v, true).code()].size();
        });
    }

    DpllResult run() {
        for (const Clause& c : cnf_.clauses) {
            if (c.empty() || (c.size() == 1 && !assume(c[0]))) return {Result::Unsat, 0};
        }
        struct Frame {
            std::size_t trail;
            Lit tried;
            bool second;
        };
        std::vector<Frame> frames;
        while (true) {
            const auto next =
                std::ranges::find_if(order_, [&](Var v) { return values_[v] == Value::Unset; });
            if (next == order_.end()) return {Result::Sat, decisions_};
            if (++decisions_ > limit_) return {Result::Unknown, decisions_};
            frames.push_back({trail_.size(), Lit(*next), false});
            bool ok = assume(Lit(*next));
            while (!ok) {
                while (!frames.empty() && frames.back().second) frames.pop_back();
                if (frames.empty()) return {Result::Unsat, decisions_};
                Frame& f = frames.back();
                while (trail_.size() > f.trail) {
                    values_[trail_.back().var()] = Value::Unset;
                    trail_.pop_back();
                }
                f.second = true;
                ok = assume(~f.tried);
            }
        }
    }

  private:
    [[nodiscard]] Value value(Lit l) const {
        const Value v = values_[l.var()];
        if (v == Value::Unset) return v;
        return (v == Value::True) != l.negated() ? Value::True : Value::False;
    }
    void set(Lit l) {
        values_[l.var()] = l.negated() ? Value::False : Value::True;
        trail_.push_back(l);
    }
    [[nodiscard]] bool assume(Lit l) {
        if (value(l) != Value::Unset) return value(l) == Value::True;
        std::size_t head = trail_.size();
        set(l);
        while (head < trail_.size()) {
            const Lit gone = ~trail_[head++];
            for (const std::size_t c : occurs_[gone.code()]) {
                std::optional<Lit> last;
                std::size_t unset = 0;
                bool satisfied = false;
                for (const Lit q : cnf_.clauses[c]) {
                    const Value v = value(q);
                    satisfied = satisfied || v == Value::True;
                    if (v == Value::Unset) {
                        ++unset;
                        last = q;
                    }
                }
                if (satisfied || unset > 1) continue;
                if (unset == 0) return false;
                set(*last);
            }
        }
        return true;
    }

    const Cnf& cnf_;
    std::uint64_t limit_;
    std::vector<Value> values_;
    std::vector<std::vector<std::size_t>> occurs_;
    std::vector<Var> order_;
    std::vector<Lit> trail_;
    std::uint64_t decisions_ = 0;
};

}  // namespace

DpllResult solve_dpll(const Cnf& cnf, std::uint64_t max_decisions) {
    return Dpll(cnf, max_decisions).run();
}

}  // namespace buildbook
