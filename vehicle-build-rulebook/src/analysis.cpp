#include "buildbook/analysis.hpp"

#include <algorithm>
#include <set>

namespace buildbook {

namespace {

[[nodiscard]] Encoder encode_strict(const Rulebook& book, const std::vector<RuleId>& rules) {
    Encoder e(book);
    for (const RuleId r : rules) e.require(*book.rules[r].condition);
    return e;
}

// Once every option is chosen, everything else follows by propagation, so the search need not visit
// the thousands of helper variables behind a mass limit.
void decide_only_options(Solver& solver, const Rulebook& book) {
    for (auto v = static_cast<Var>(book.options.size()); v < solver.var_count(); ++v) {
        solver.never_decide(v);
    }
}

}  // namespace

Analyser::Analyser(const Rulebook& book, Date date)
    : book_(book),
      active_(book.active_rules(date)),
      strict_(encode_strict(book, active_)),
      labelled_(book) {
    for (const RuleId r : active_) {
        // Rules with equal conditions could share a literal; a label of its own keeps them apart.
        const Lit holds_lit = labelled_.define(*book.rules[r].condition);
        const Lit label(labelled_.cnf().new_var());
        labelled_.cnf().add({~label, holds_lit});
        labelled_.cnf().add({label, ~holds_lit});
        rule_lits_.push_back(label);
    }
    strict_solver_ = Solver(strict_.cnf());
    labelled_solver_ = Solver(labelled_.cnf());
    decide_only_options(strict_solver_, book_);
    decide_only_options(labelled_solver_, book_);
}

bool Analyser::possible(std::span<const OptionId> picks) {
    std::vector<Lit> assume;
    for (const OptionId id : picks) assume.push_back(Encoder::option(id));
    return strict_solver_.solve(assume) == Result::Sat;
}

std::vector<Lit> Analyser::shrink(std::vector<Lit> core) {
    // Try the core without each member in turn. If it is still impossible the member was not
    // needed, and the solver's new core may drop several more at once.
    std::size_t i = 0;
    while (i < core.size()) {
        std::vector<Lit> trial = core;
        trial.erase(trial.begin() + static_cast<std::ptrdiff_t>(i));
        if (labelled_solver_.solve(trial) == Result::Unsat) {
            const std::vector<Lit>& smaller = labelled_solver_.core();
            // Keep the original order: members before i are already known to be necessary.
            std::erase_if(trial,
                          [&](Lit l) { return std::ranges::find(smaller, l) == smaller.end(); });
            core = std::move(trial);
        } else {
            ++i;
        }
    }
    return core;
}

std::optional<Conflict> Analyser::why_impossible(std::span<const OptionId> picks,
                                                 std::span<const OptionId> refused) {
    // Picks are assumed first so the solver blames rules that act on them directly.
    std::vector<Lit> assume;
    for (const OptionId id : picks) assume.push_back(Encoder::option(id));
    for (const OptionId id : refused) assume.push_back(~Encoder::option(id));
    assume.insert(assume.end(), rule_lits_.begin(), rule_lits_.end());
    if (labelled_solver_.solve(assume) == Result::Sat) return std::nullopt;

    Conflict why;
    for (const Lit l : shrink(labelled_solver_.core())) {
        if (l.var() < book_.options.size()) {
            (l.negated() ? why.refused : why.picked).push_back(l.var());
        } else {
            const auto at = std::ranges::find(rule_lits_, l) - rule_lits_.begin();
            why.rules.push_back(active_[static_cast<std::size_t>(at)]);
        }
    }
    std::ranges::sort(why.picked);
    std::ranges::sort(why.refused);
    std::ranges::sort(why.rules);
    return why;
}

std::vector<Status> Analyser::guide(std::span<const OptionId> picks) {
    std::vector<Lit> assume;
    for (const OptionId id : picks) assume.push_back(Encoder::option(id));
    if (strict_solver_.solve(assume) != Result::Sat) return {};

    // One vehicle settles one half of the question for every option at once, so most options never
    // need a search of their own. Preferring values not seen yet makes each vehicle settle more.
    const std::size_t n = book_.options.size();
    std::vector<std::uint8_t> can_have(n, 0);
    std::vector<std::uint8_t> can_lack(n, 0);
    const auto harvest = [&] {
        for (std::size_t i = 0; i < n; ++i) {
            const Var v = static_cast<Var>(i);
            (strict_solver_.model(v) ? can_have : can_lack)[i] = 1;
        }
    };
    harvest();
    for (std::size_t i = 0; i < n; ++i) {
        for (const bool want : {true, false}) {
            std::vector<std::uint8_t>& known = want ? can_have : can_lack;
            if (known[i] != 0) continue;
            for (std::size_t j = i; j < n; ++j) {
                if (can_have[j] == 0 || can_lack[j] == 0) {
                    strict_solver_.prefer(static_cast<Var>(j), can_have[j] == 0);
                }
            }
            assume.push_back(Lit(static_cast<Var>(i), !want));
            if (strict_solver_.solve(assume) == Result::Sat) harvest();
            assume.pop_back();
        }
    }
    std::vector<Status> out(n, Status::Open);
    for (std::size_t i = 0; i < n; ++i) {
        if (can_have[i] == 0) out[i] = Status::Blocked;
        if (can_lack[i] == 0) out[i] = Status::Fixed;
    }
    return out;
}

std::optional<Repair> Analyser::repair(const Selection& order) {
    // Each choice the customer made is something to keep if we can. "No tow bar" counts as a
    // choice.
    Encoder work = strict_;
    std::vector<Lit> dropped;
    for (const Family& f : book_.families) {
        if (f.choice == Choice::Any) {
            for (const OptionId id : f.options) dropped.push_back(Lit(id, order.has(id)));
            continue;
        }
        std::vector<ExprPtr> picked;
        std::vector<ExprPtr> all;
        for (const OptionId id : f.options) {
            if (order.has(id)) picked.push_back(Expr::pick(id));
            all.push_back(Expr::pick(id));
        }
        if (!picked.empty()) {
            // If the order names two engines, keeping either one of them will do.
            dropped.push_back(~work.define(*Expr::combine(Expr::Kind::Or, std::move(picked))));
        } else if (f.choice == Choice::Optional) {
            dropped.push_back(work.define(*Expr::combine(Expr::Kind::Or, std::move(all))));
        }
    }
    Solver solver(work.cnf());
    decide_only_options(solver, book_);
    if (solver.solve() == Result::Unsat) return std::nullopt;
    for (std::size_t i = 0; i < book_.options.size(); ++i) {
        solver.prefer(static_cast<Var>(i), order.has(static_cast<OptionId>(i)));
    }

    // Allow no changes, then one, then two. The first that works is the fewest possible.
    std::size_t loaded = work.cnf().clauses.size();
    for (std::int64_t allowed = 0;; ++allowed) {
        const Lit within = work.at_most(dropped, allowed, Encoder::Meaning::Implied);
        solver.reserve_vars(work.cnf().vars);
        decide_only_options(solver, book_);
        for (; loaded < work.cnf().clauses.size(); ++loaded) {
            solver.add_clause(work.cnf().clauses[loaded]);
        }
        const Lit assume[] = {within};
        if (solver.solve(assume) == Result::Sat) break;
    }
    Repair out;
    out.build = Selection(book_.options.size());
    for (std::size_t i = 0; i < book_.options.size(); ++i) {
        if (solver.model(static_cast<Var>(i))) out.build.set(static_cast<OptionId>(i));
    }
    for (std::size_t f = 0; f < book_.families.size(); ++f) {
        const Family& family = book_.families[f];
        const auto family_id = static_cast<FamilyId>(f);
        std::vector<OptionId> removed;
        std::vector<OptionId> added;
        for (const OptionId id : family.options) {
            if (order.has(id) && !out.build.has(id)) removed.push_back(id);
            if (!order.has(id) && out.build.has(id)) added.push_back(id);
        }
        if (family.choice == Choice::Any) {  // accessories do not replace one another
            for (const OptionId id : removed) out.changes.push_back({family_id, id, {}});
            for (const OptionId id : added) out.changes.push_back({family_id, {}, id});
            continue;
        }
        for (std::size_t i = 0; i < std::max(removed.size(), added.size()); ++i) {
            Change c;
            c.family = family_id;
            if (i < removed.size()) c.remove = removed[i];
            if (i < added.size()) c.add = added[i];
            out.changes.push_back(c);
        }
    }
    return out;
}

Health Analyser::health() {
    Health h;
    const std::vector<Status> status = guide({});
    if (status.empty()) {
        h.nothing_buildable = why_impossible({});
        return h;
    }
    for (std::size_t i = 0; i < status.size(); ++i) {
        const auto id = static_cast<OptionId>(i);
        if (status[i] == Status::Blocked) h.dead.push_back({id, *why_impossible({&id, 1})});
        if (status[i] == Status::Fixed) h.always_fitted.push_back(id);
    }
    // A rule is redundant if no vehicle breaks it while obeying the rest. Rules already found
    // redundant are left out of "the rest", so everything listed can be deleted together. Going
    // backwards keeps the older of two equal rules.
    std::vector<std::uint8_t> kept(active_.size(), 1);
    for (std::size_t r = active_.size(); r-- > 0;) {
        std::vector<Lit> assume{~rule_lits_[r]};
        for (std::size_t other = 0; other < active_.size(); ++other) {
            if (other != r && kept[other] != 0) assume.push_back(rule_lits_[other]);
        }
        if (labelled_solver_.solve(assume) == Result::Sat) continue;
        kept[r] = 0;
        RedundantRule found{active_[r], {}};
        for (const Lit l : shrink(labelled_solver_.core())) {
            if (l == ~rule_lits_[r]) continue;
            const auto at = std::ranges::find(rule_lits_, l) - rule_lits_.begin();
            found.implied_by.push_back(active_[static_cast<std::size_t>(at)]);
        }
        std::ranges::sort(found.implied_by);
        h.redundant.push_back(std::move(found));
    }
    std::ranges::reverse(h.redundant);
    return h;
}

std::vector<Lit> Analyser::literals_of(const Conflict& c) const {
    std::vector<Lit> out;
    for (const OptionId id : c.picked) out.push_back(Encoder::option(id));
    for (const OptionId id : c.refused) out.push_back(~Encoder::option(id));
    for (const RuleId r : c.rules) {
        const auto at = std::ranges::find(active_, r) - active_.begin();
        out.push_back(rule_lits_.at(static_cast<std::size_t>(at)));
    }
    return out;
}

ProofVerdict Analyser::certify(const Conflict& conflict) const {
    const std::vector<Lit> assume = literals_of(conflict);
    ProofLog log;
    Solver solver;
    solver.log_proof_to(&log);
    solver.reserve_vars(labelled_.cnf().vars);
    for (const Clause& c : labelled_.cnf().clauses) solver.add_clause(c);
    if (solver.solve(assume) != Result::Unsat) {
        return {false, 0, "the solver found a vehicle, so this is not a conflict"};
    }
    Clause claim;
    for (const Lit l : assume) claim.push_back(~l);
    return check_proof(labelled_.cnf(), log, claim);
}

SolverStats Analyser::stats() const {
    SolverStats total = strict_solver_.stats();
    const SolverStats& other = labelled_solver_.stats();
    total.solves += other.solves;
    total.decisions += other.decisions;
    total.propagations += other.propagations;
    total.conflicts += other.conflicts;
    total.restarts += other.restarts;
    total.learnt += other.learnt;
    total.deleted += other.deleted;
    return total;
}

std::vector<RuleEffect> compare_dates(const Rulebook& book, Date before, Date after) {
    Encoder encoder(book);
    std::vector<Lit> lits;
    for (const Rule& r : book.rules) lits.push_back(encoder.define(*r.condition));
    Solver solver(encoder.cnf());

    std::vector<RuleEffect> effects;
    for (std::size_t r = 0; r < book.rules.size(); ++r) {
        const bool was = book.rules[r].active_on(before);
        const bool will = book.rules[r].active_on(after);
        if (was == will) continue;
        // A new rule matters if a vehicle that is fine before breaks it. A rule that ends matters
        // if a vehicle that is fine afterwards broke it.
        const Date side = will ? before : after;
        std::vector<Lit> assume{~lits[r]};
        for (std::size_t other = 0; other < book.rules.size(); ++other) {
            if (book.rules[other].active_on(side)) assume.push_back(lits[other]);
        }
        RuleEffect effect{static_cast<RuleId>(r), will, std::nullopt};
        if (solver.solve(assume) == Result::Sat) {
            Selection s(book.options.size());
            for (std::size_t i = 0; i < book.options.size(); ++i) {
                if (solver.model(static_cast<Var>(i))) s.set(static_cast<OptionId>(i));
            }
            effect.example = std::move(s);
        }
        effects.push_back(std::move(effect));
    }
    return effects;
}

std::vector<Date> change_dates(const Rulebook& book) {
    std::set<Date> dates;
    for (const Rule& r : book.rules) {
        if (r.from) dates.insert(*r.from);
        if (r.until) {
            dates.insert(Date{std::chrono::sys_days(*r.until) + std::chrono::days(1)});
        }
    }
    return {dates.begin(), dates.end()};
}

}  // namespace buildbook
