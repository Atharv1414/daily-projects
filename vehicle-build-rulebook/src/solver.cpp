#include "buildbook/solver.hpp"

#include <algorithm>
#include <cassert>

#include "buildbook/proof.hpp"

namespace buildbook {

std::uint64_t luby(std::uint64_t index) {
    // Find the finite subsequence that contains the index, then the position inside it.
    std::uint64_t size = 1;
    std::uint64_t exponent = 0;
    while (size < index + 1) {
        size = 2 * size + 1;
        ++exponent;
    }
    while (size - 1 != index) {
        size = (size - 1) / 2;
        --exponent;
        index %= size;
    }
    return std::uint64_t{1} << exponent;
}

Solver::Solver(SolverOptions options)
    : options_(std::move(options)), next_reduce_(options_.first_reduce) {}

Solver::Solver(const Cnf& cnf, SolverOptions options) : Solver(std::move(options)) {
    reserve_vars(cnf.vars);
    for (const Clause& c : cnf.clauses) {
        if (!add_clause(c)) break;
    }
}

Var Solver::new_var() {
    const Var v = var_count();
    assign_.push_back(Value::Unset);
    level_of_.push_back(0);
    reason_.push_back(kNoClause);
    phase_.push_back(0);
    decidable_.push_back(1);
    activity_.push_back(0.0);
    seen_.push_back(0);
    heap_index_.push_back(-1);
    watches_.emplace_back();
    watches_.emplace_back();
    level_stamp_.push_back(0);
    heap_insert(v);
    return v;
}

void Solver::reserve_vars(std::uint32_t count) {
    while (var_count() < count) (void)new_var();
}

bool Solver::add_clause(std::span<const Lit> literals) {
    backtrack(0);
    if (!consistent_) return false;
    Clause c(literals.begin(), literals.end());
    std::ranges::sort(c);
    c.erase(std::ranges::unique(c).begin(), c.end());
    for (std::size_t i = 0; i < c.size(); ++i) {
        if (value(c[i]) == Value::True) return true;
        if (i > 0 && c[i] == ~c[i - 1]) return true;  // "x or not x" says nothing
    }
    std::erase_if(c, [&](Lit l) { return value(l) == Value::False; });
    if (c.empty()) {
        consistent_ = false;
    } else if (c.size() == 1) {
        enqueue(c[0], kNoClause);
        consistent_ = propagate() == kNoClause;
    } else {
        attach(store(c, false, 0));
    }
    if (!consistent_ && proof_ != nullptr) proof_->learn({});
    return consistent_;
}

Solver::ClauseRef Solver::store(std::span<const Lit> literals, bool learnt, std::uint32_t lbd) {
    ClauseRef ref = 0;
    if (free_headers_.empty()) {
        ref = static_cast<ClauseRef>(clauses_.size());
        clauses_.emplace_back();
    } else {
        ref = free_headers_.back();
        free_headers_.pop_back();
    }
    clauses_[ref] = {static_cast<std::uint32_t>(arena_.size()),
                     static_cast<std::uint32_t>(literals.size()),
                     lbd,
                     0.0F,
                     learnt,
                     true};
    arena_.insert(arena_.end(), literals.begin(), literals.end());
    return ref;
}

void Solver::attach(ClauseRef ref) {
    const Lit a = arena_[clauses_[ref].start];
    const Lit b = arena_[clauses_[ref].start + 1];
    watches_[(~a).code()].push_back({ref, b});
    watches_[(~b).code()].push_back({ref, a});
}

void Solver::enqueue(Lit l, ClauseRef reason) {
    const Var v = l.var();
    assign_[v] = l.negated() ? Value::False : Value::True;
    level_of_[v] = level();
    reason_[v] = reason;
    trail_.push_back(l);
}

// Each clause is watched through two of its literals. Nothing needs doing until one of the two
// becomes false, so most clauses are never touched and backtracking costs nothing here.
Solver::ClauseRef Solver::propagate() {
    ClauseRef conflict = kNoClause;
    while (queue_head_ < trail_.size() && conflict == kNoClause) {
        const Lit now_true = trail_[queue_head_++];
        ++stats_.propagations;
        std::vector<Watch>& list = watches_[now_true.code()];
        const Lit now_false = ~now_true;
        std::size_t keep = 0;
        std::size_t i = 0;
        while (i < list.size()) {
            const Watch w = list[i++];
            if (value(w.blocker) == Value::True) {
                list[keep++] = w;
                continue;
            }
            const Header& h = clauses_[w.clause];
            Lit* lits = arena_.data() + h.start;
            if (lits[0] == now_false) std::swap(lits[0], lits[1]);
            const Lit other = lits[0];
            if (other != w.blocker && value(other) == Value::True) {
                list[keep++] = {w.clause, other};
                continue;
            }
            bool moved = false;
            for (std::uint32_t k = 2; k < h.size; ++k) {
                if (value(lits[k]) != Value::False) {
                    std::swap(lits[1], lits[k]);
                    watches_[(~lits[1]).code()].push_back({w.clause, other});
                    moved = true;
                    break;
                }
            }
            if (moved) continue;
            list[keep++] = {w.clause, other};
            if (value(other) == Value::False) {
                conflict = w.clause;
                while (i < list.size()) list[keep++] = list[i++];
            } else {
                enqueue(other, w.clause);
            }
        }
        list.resize(keep);
    }
    return conflict;
}

void Solver::backtrack(std::uint32_t target) {
    if (level() <= target) return;
    const std::size_t start = level_starts_[target];
    for (std::size_t i = trail_.size(); i-- > start;) {
        const Var v = trail_[i].var();
        phase_[v] = assign_[v] == Value::True ? 1 : 0;
        assign_[v] = Value::Unset;
        reason_[v] = kNoClause;
        if (heap_index_[v] < 0 && decidable_[v] != 0) heap_insert(v);
    }
    trail_.resize(start);
    level_starts_.resize(target);
    queue_head_ = start;
}

// Walks back from the conflict until one literal of the current level is left (the first unique
// implication point). The clause found is implied by the formula and would have prevented this.
std::uint32_t Solver::analyse(ClauseRef conflict) {
    learnt_.assign(1, Lit{});
    std::uint32_t open = 0;
    std::size_t index = trail_.size();
    ClauseRef reason = conflict;
    std::optional<Lit> pivot;
    do {
        Header& h = clauses_[reason];
        if (h.learnt) bump_clause(h);
        for (std::uint32_t k = 0; k < h.size; ++k) {
            const Lit q = arena_[h.start + k];
            if (pivot && q == *pivot) continue;
            const Var v = q.var();
            if (seen_[v] != 0 || level_of_[v] == 0) continue;
            seen_[v] = 1;
            to_clear_.push_back(v);
            bump_var(v);
            if (level_of_[v] == level()) {
                ++open;
            } else {
                learnt_.push_back(q);
            }
        }
        do {
            --index;
        } while (seen_[trail_[index].var()] == 0);
        pivot = trail_[index];
        reason = reason_[pivot->var()];
        seen_[pivot->var()] = 0;
        --open;
    } while (open > 0);
    learnt_[0] = ~*pivot;

    const std::size_t before = learnt_.size();
    if (options_.minimise) {
        learnt_.erase(
            std::remove_if(learnt_.begin() + 1, learnt_.end(), [&](Lit l) { return redundant(l); }),
            learnt_.end());
    }
    stats_.literals_minimised += before - learnt_.size();
    for (const Var v : to_clear_) seen_[v] = 0;
    to_clear_.clear();

    if (learnt_.size() == 1) return 0;
    auto deepest = std::max_element(learnt_.begin() + 1, learnt_.end(), [&](Lit a, Lit b) {
        return level_of_[a.var()] < level_of_[b.var()];
    });
    std::iter_swap(learnt_.begin() + 1, deepest);
    return level_of_[learnt_[1].var()];
}

// A literal can go if everything that led to it is already in the clause (or fixed for good).
bool Solver::redundant(Lit l) {
    if (reason_[l.var()] == kNoClause) return false;
    const std::size_t undo_from = to_clear_.size();
    stack_.assign(1, l);
    while (!stack_.empty()) {
        const Lit top = stack_.back();
        stack_.pop_back();
        const Header& h = clauses_[reason_[top.var()]];
        for (std::uint32_t k = 0; k < h.size; ++k) {
            const Lit q = arena_[h.start + k];
            const Var v = q.var();
            if (v == top.var() || seen_[v] != 0 || level_of_[v] == 0) continue;
            if (reason_[v] == kNoClause) {
                for (std::size_t i = undo_from; i < to_clear_.size(); ++i) seen_[to_clear_[i]] = 0;
                to_clear_.resize(undo_from);
                return false;
            }
            seen_[v] = 1;
            to_clear_.push_back(v);
            stack_.push_back(q);
        }
    }
    return true;
}

// `failed` is an assumption found false. Trace it back to the assumptions that made it so.
void Solver::analyse_final(Lit failed) {
    core_.assign(1, failed);
    if (level_of_[failed.var()] == 0) return;
    seen_[failed.var()] = 1;
    for (std::size_t i = trail_.size(); i-- > level_starts_[0];) {
        const Var v = trail_[i].var();
        if (seen_[v] == 0) continue;
        seen_[v] = 0;
        if (reason_[v] == kNoClause) {
            core_.push_back(trail_[i]);  // a decision here is always an assumption
            continue;
        }
        const Header& h = clauses_[reason_[v]];
        for (std::uint32_t k = 0; k < h.size; ++k) {
            const Var u = arena_[h.start + k].var();
            if (u != v && level_of_[u] > 0) seen_[u] = 1;
        }
    }
}

std::uint32_t Solver::count_levels(std::span<const Lit> literals) {
    ++stamp_;
    std::uint32_t count = 0;
    for (const Lit l : literals) {
        // Levels never exceed the number of variables, so the stamp array is large enough.
        std::uint64_t& mark = level_stamp_[level_of_[l.var()] % level_stamp_.size()];
        if (mark != stamp_) {
            mark = stamp_;
            ++count;
        }
    }
    return count;
}

Result Solver::solve(std::span<const Lit> assumptions) {
    ++stats_.solves;
    core_.clear();
    backtrack(0);
    if (!consistent_) return Result::Unsat;

    const std::uint64_t first_conflict = stats_.conflicts;
    std::uint64_t run = 0;
    std::uint64_t run_left = options_.restart_unit * luby(run);
    while (true) {
        const ClauseRef conflict = propagate();
        if (conflict != kNoClause) {
            ++stats_.conflicts;
            if (level() == 0) {
                consistent_ = false;
                if (proof_ != nullptr) proof_->learn({});
                return Result::Unsat;
            }
            const std::uint32_t target = analyse(conflict);
            const std::uint32_t lbd = count_levels(learnt_);
            if (proof_ != nullptr) proof_->learn(learnt_);
            backtrack(target);
            ++stats_.learnt;
            stats_.learnt_literals += learnt_.size();
            if (learnt_.size() == 1) {
                enqueue(learnt_[0], kNoClause);
            } else {
                const ClauseRef ref = store(learnt_, true, lbd);
                learnts_.push_back(ref);
                attach(ref);
                bump_clause(clauses_[ref]);
                enqueue(learnt_[0], ref);
            }
            var_step_ /= options_.activity_decay;
            clause_step_ /= 0.999F;
            if (run_left > 0) --run_left;
            const std::uint64_t used = stats_.conflicts - first_conflict;
            if ((options_.max_conflicts && used >= *options_.max_conflicts) ||
                (used % 256 == 0 && options_.stop.stop_requested())) {
                backtrack(0);
                return Result::Unknown;
            }
            continue;
        }
        if (options_.restarts && run_left == 0) {
            ++stats_.restarts;
            run_left = options_.restart_unit * luby(++run);
            backtrack(static_cast<std::uint32_t>(assumptions.size()));  // keep the assumptions
            continue;
        }
        if (options_.delete_learnts && learnts_.size() >= next_reduce_) {
            reduce_learnts();
            next_reduce_ += options_.first_reduce / 4;
        }
        // Assumptions are taken as the first decisions, one level each.
        std::optional<Lit> next;
        while (level() < assumptions.size()) {
            const Lit a = assumptions[level()];
            if (value(a) == Value::True) {
                level_starts_.push_back(trail_.size());  // already implied: an empty level
            } else if (value(a) == Value::False) {
                analyse_final(a);
                backtrack(0);
                return Result::Unsat;
            } else {
                next = a;
                break;
            }
        }
        if (!next) next = pick_branch();
        if (!next) {
            model_ = assign_;
            backtrack(0);
            return Result::Sat;
        }
        ++stats_.decisions;
        level_starts_.push_back(trail_.size());
        enqueue(*next, kNoClause);
    }
}

void Solver::reduce_learnts() {
    // Drop the worse half. Clauses that link two levels or fewer are worth keeping for good, and a
    // clause that is the reason for a current assignment cannot go.
    std::vector<ClauseRef> candidates;
    std::vector<ClauseRef> kept;
    for (const ClauseRef ref : learnts_) {
        const Header& h = clauses_[ref];
        const Lit first = arena_[h.start];
        const bool locked = value(first) == Value::True && reason_[first.var()] == ref;
        (h.lbd <= 2 || locked ? kept : candidates).push_back(ref);
    }
    std::ranges::sort(candidates, [&](ClauseRef a, ClauseRef b) {
        const Header& x = clauses_[a];
        const Header& y = clauses_[b];
        return x.lbd != y.lbd ? x.lbd < y.lbd : x.activity > y.activity;
    });
    const std::size_t keep = candidates.size() / 2;
    kept.insert(kept.end(), candidates.begin(),
                candidates.begin() + static_cast<std::ptrdiff_t>(keep));
    for (std::size_t i = keep; i < candidates.size(); ++i) {
        Header& h = clauses_[candidates[i]];
        h.live = false;
        dead_literals_ += h.size;
        ++stats_.deleted;
        if (proof_ != nullptr) {
            const auto begin = arena_.begin() + static_cast<std::ptrdiff_t>(h.start);
            proof_->forget(Clause(begin, begin + static_cast<std::ptrdiff_t>(h.size)));
        }
    }
    for (std::vector<Watch>& list : watches_) {
        std::erase_if(list, [&](const Watch& w) { return !clauses_[w.clause].live; });
    }
    free_headers_.insert(free_headers_.end(),
                         candidates.begin() + static_cast<std::ptrdiff_t>(keep), candidates.end());
    learnts_ = std::move(kept);
    if (dead_literals_ * 3 > arena_.size()) compact();
}

void Solver::compact() {
    std::vector<Lit> fresh;
    fresh.reserve(arena_.size() - dead_literals_);
    for (Header& h : clauses_) {
        if (!h.live) continue;
        const auto begin = arena_.begin() + static_cast<std::ptrdiff_t>(h.start);
        h.start = static_cast<std::uint32_t>(fresh.size());
        fresh.insert(fresh.end(), begin, begin + static_cast<std::ptrdiff_t>(h.size));
    }
    arena_ = std::move(fresh);
    dead_literals_ = 0;
}

std::optional<Lit> Solver::pick_branch() {
    while (!heap_.empty()) {
        const Var v = heap_pop();
        if (assign_[v] == Value::Unset && decidable_[v] != 0) return Lit(v, phase_[v] == 0);
    }
    return std::nullopt;
}

void Solver::bump_var(Var v) {
    activity_[v] += var_step_;
    if (activity_[v] > 1e100) {
        for (double& a : activity_) a *= 1e-100;
        var_step_ *= 1e-100;
    }
    if (heap_index_[v] >= 0) heap_up(static_cast<std::size_t>(heap_index_[v]));
}

void Solver::bump_clause(Header& h) {
    h.activity += clause_step_;
    if (h.activity > 1e20F) {
        for (const ClauseRef ref : learnts_) clauses_[ref].activity *= 1e-20F;
        clause_step_ *= 1e-20F;
    }
}

void Solver::heap_insert(Var v) {
    heap_index_[v] = static_cast<std::int64_t>(heap_.size());
    heap_.push_back(v);
    heap_up(heap_.size() - 1);
}

Var Solver::heap_pop() {
    const Var top = heap_.front();
    heap_index_[top] = -1;
    const Var last = heap_.back();
    heap_.pop_back();
    if (!heap_.empty()) {
        heap_[0] = last;
        heap_index_[last] = 0;
        heap_down(0);
    }
    return top;
}

void Solver::heap_up(std::size_t i) {
    const Var v = heap_[i];
    while (i > 0) {
        const std::size_t parent = (i - 1) / 2;
        if (activity_[heap_[parent]] >= activity_[v]) break;
        heap_[i] = heap_[parent];
        heap_index_[heap_[i]] = static_cast<std::int64_t>(i);
        i = parent;
    }
    heap_[i] = v;
    heap_index_[v] = static_cast<std::int64_t>(i);
}

void Solver::heap_down(std::size_t i) {
    const Var v = heap_[i];
    while (true) {
        std::size_t child = 2 * i + 1;
        if (child >= heap_.size()) break;
        if (child + 1 < heap_.size() && activity_[heap_[child + 1]] > activity_[heap_[child]]) {
            ++child;
        }
        if (activity_[v] >= activity_[heap_[child]]) break;
        heap_[i] = heap_[child];
        heap_index_[heap_[i]] = static_cast<std::int64_t>(i);
        i = child;
    }
    heap_[i] = v;
    heap_index_[v] = static_cast<std::int64_t>(i);
}

}  // namespace buildbook
