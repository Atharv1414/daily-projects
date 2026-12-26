#include "buildbook/proof.hpp"

#include <algorithm>
#include <unordered_map>

namespace buildbook {

std::string ProofLog::to_drat() const {
    std::string out;
    for (const Step& s : steps_) {
        if (s.is_delete) out += "d ";
        for (const Lit l : s.clause) out += std::to_string(l.dimacs()) + " ";
        out += "0\n";
    }
    return out;
}

namespace {

class Checker {
  public:
    explicit Checker(const Cnf& cnf)
        : values_(cnf.vars, Value::Unset), watching_(2 * std::size_t{cnf.vars}) {
        for (const Clause& c : cnf.clauses) add(c);
    }

    [[nodiscard]] bool contradiction() const { return contradiction_; }

    [[nodiscard]] bool implied(const Clause& clause) {
        if (contradiction_) return true;
        const std::size_t mark = trail_.size();
        bool conflict = false;
        for (const Lit l : clause) {
            const Value v = value(l);
            if (v == Value::True) {
                conflict = true;  // already certain
                break;
            }
            if (v == Value::Unset) assign(~l);
        }
        conflict = conflict || !settle();
        while (trail_.size() > mark) {
            values_[trail_.back().var()] = Value::Unset;
            trail_.pop_back();
        }
        head_ = mark;
        return conflict;
    }

    void add(Clause clause) {
        std::ranges::sort(clause);
        clause.erase(std::ranges::unique(clause).begin(), clause.end());
        // Put literals that are not false first, so that the two watched are sound.
        std::ranges::stable_partition(clause, [&](Lit l) { return value(l) != Value::False; });
        const auto usable = static_cast<std::size_t>(
            std::ranges::count_if(clause, [&](Lit l) { return value(l) != Value::False; }));
        if (usable == 0) {
            contradiction_ = true;
            return;
        }
        if (usable == 1) {
            if (value(clause[0]) == Value::Unset) {
                assign(clause[0]);
                if (!settle()) contradiction_ = true;
            }
            return;  // certain from here on, so the clause itself is no longer needed
        }
        const std::size_t id = store_.size();
        index_[hash(clause)].push_back(id);
        watching_[clause[0].code()].push_back(id);
        watching_[clause[1].code()].push_back(id);
        store_.push_back(std::move(clause));
    }

    void remove(Clause clause) {
        std::ranges::sort(clause);
        const auto found = index_.find(hash(clause));
        if (found == index_.end()) return;  // was a unit when added: nothing stored
        for (std::size_t i = 0; i < found->second.size(); ++i) {
            Clause stored = store_[found->second[i]];
            std::ranges::sort(stored);
            if (stored == clause) {
                store_[found->second[i]].clear();
                found->second.erase(found->second.begin() + static_cast<std::ptrdiff_t>(i));
                return;
            }
        }
    }

  private:
    [[nodiscard]] Value value(Lit l) const {
        const Value v = values_[l.var()];
        if (v == Value::Unset) return v;
        return (v == Value::True) != l.negated() ? Value::True : Value::False;
    }
    void assign(Lit l) {
        values_[l.var()] = l.negated() ? Value::False : Value::True;
        trail_.push_back(l);
    }
    // Order does not matter to the hash, because the solver reorders literals as it works.
    [[nodiscard]] static std::uint64_t hash(const Clause& c) {
        std::uint64_t sum = c.size();
        for (const Lit l : c) {
            const std::uint64_t x = (std::uint64_t{l.code()} + 1) * 0x9E3779B97F4A7C15ULL;
            sum += x ^ (x >> 29U);
        }
        return sum;
    }
    // Propagates to a fixed point. False means a clause has every literal false.
    [[nodiscard]] bool settle() {
        while (head_ < trail_.size()) {
            const Lit falsified = ~trail_[head_++];
            std::vector<std::size_t>& list = watching_[falsified.code()];
            for (std::size_t i = 0; i < list.size();) {
                Clause& c = store_[list[i]];
                if (c.empty()) {  // deleted
                    list[i] = list.back();
                    list.pop_back();
                    continue;
                }
                const std::size_t mine = c[0] == falsified ? 0 : 1;
                const Lit other = c[1 - mine];
                if (value(other) == Value::True) {
                    ++i;
                    continue;
                }
                std::size_t k = 2;
                while (k < c.size() && value(c[k]) == Value::False) ++k;
                if (k < c.size()) {
                    std::swap(c[mine], c[k]);
                    watching_[c[mine].code()].push_back(list[i]);
                    list[i] = list.back();
                    list.pop_back();
                    continue;
                }
                if (value(other) == Value::False) return false;
                assign(other);
                ++i;
            }
        }
        return true;
    }

    std::vector<Value> values_;
    std::vector<std::vector<std::size_t>> watching_;
    std::vector<Clause> store_;
    std::unordered_map<std::uint64_t, std::vector<std::size_t>> index_;
    std::vector<Lit> trail_;
    std::size_t head_ = 0;
    bool contradiction_ = false;
};

}  // namespace

ProofVerdict check_proof(const Cnf& cnf, const ProofLog& log, const Clause& claim) {
    Checker checker(cnf);
    ProofVerdict verdict;
    for (const ProofLog::Step& step : log.steps()) {
        if (checker.contradiction()) break;
        if (step.is_delete) {
            checker.remove(step.clause);
            continue;
        }
        ++verdict.checked;
        if (!checker.implied(step.clause)) {
            verdict.problem =
                "learnt clause " + std::to_string(verdict.checked) + " does not follow";
            return verdict;
        }
        checker.add(step.clause);
    }
    verdict.valid = checker.implied(claim);
    if (!verdict.valid) verdict.problem = "the proof does not reach the claim";
    return verdict;
}

}  // namespace buildbook
