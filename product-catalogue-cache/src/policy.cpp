#include "pcc/policy.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pcc {
namespace {

void require_capacity(std::size_t capacity) {
    if (capacity == 0) {
        throw std::invalid_argument("cache capacity must be at least 1");
    }
}

}  // namespace

std::string_view to_string(PolicyKind kind) noexcept {
    switch (kind) {
        case PolicyKind::Lru:
            return "lru";
        case PolicyKind::Slru:
            return "slru";
        case PolicyKind::Arc:
            return "arc";
        case PolicyKind::WTinyLfu:
            return "wtinylfu";
    }
    return "unknown";
}

std::optional<PolicyKind> parse_policy_kind(std::string_view text) noexcept {
    for (const PolicyKind kind : all_policy_kinds()) {
        if (to_string(kind) == text) {
            return kind;
        }
    }
    return std::nullopt;
}

std::vector<PolicyKind> all_policy_kinds() {
    return {PolicyKind::Lru, PolicyKind::Slru, PolicyKind::Arc, PolicyKind::WTinyLfu};
}

std::unique_ptr<EvictionPolicy> make_policy(PolicyKind kind, std::size_t capacity) {
    switch (kind) {
        case PolicyKind::Lru:
            return std::make_unique<LruPolicy>(capacity);
        case PolicyKind::Slru:
            return std::make_unique<SlruPolicy>(capacity);
        case PolicyKind::Arc:
            return std::make_unique<ArcPolicy>(capacity);
        case PolicyKind::WTinyLfu:
            return std::make_unique<WTinyLfuPolicy>(capacity);
    }
    throw std::invalid_argument("unknown policy kind");
}

// ---------------------------------------------------------------- LRU

LruPolicy::LruPolicy(std::size_t capacity) : capacity_(capacity) { require_capacity(capacity); }

InsertOutcome LruPolicy::on_insert(Key key) {
    InsertOutcome outcome;
    if (list_.size() >= capacity_) {
        outcome.evicted = list_.pop_back();
    }
    list_.push_front(key);
    return outcome;
}

// ---------------------------------------------------------------- SLRU

SlruSegments::SlruSegments(std::size_t capacity, double protected_ratio)
    : capacity_(capacity),
      protected_capacity_(
          static_cast<std::size_t>(std::floor(static_cast<double>(capacity) * protected_ratio))) {
    if (!(protected_ratio >= 0.0 && protected_ratio < 1.0)) {
        throw std::invalid_argument("protected ratio must be in [0, 1)");
    }
}

void SlruSegments::on_hit(Key key) {
    if (probation_.erase(key)) {
        protected_.push_front(key);
        while (protected_.size() > protected_capacity_) {
            if (const auto demoted = protected_.pop_back()) {
                probation_.push_front(*demoted);
            }
        }
        return;
    }
    protected_.touch(key);
}

std::optional<Key> SlruSegments::victim() const {
    if (auto key = probation_.back()) {
        return key;
    }
    return protected_.back();
}

void SlruSegments::remove(Key key) {
    if (!probation_.erase(key)) {
        protected_.erase(key);
    }
}

SlruPolicy::SlruPolicy(std::size_t capacity, double protected_ratio)
    : segments_(capacity, protected_ratio) {
    require_capacity(capacity);
}

InsertOutcome SlruPolicy::on_insert(Key key) {
    InsertOutcome outcome;
    if (segments_.size() >= segments_.capacity()) {
        outcome.evicted = segments_.victim();
        if (outcome.evicted) {
            segments_.remove(*outcome.evicted);
        }
    }
    segments_.add_to_probation(key);
    return outcome;
}

// ---------------------------------------------------------------- ARC

ArcPolicy::ArcPolicy(std::size_t capacity) : capacity_(capacity) { require_capacity(capacity); }

void ArcPolicy::on_hit(Key key) {
    if (t1_.erase(key)) {
        t2_.push_front(key);
    } else {
        t2_.touch(key);
    }
}

std::optional<Key> ArcPolicy::replace(bool key_in_b2) {
    const std::size_t t1 = t1_.size();
    if (t1 > 0 && (t1 > p_ || (key_in_b2 && t1 == p_))) {
        const auto key = t1_.pop_back();
        b1_.push_front(*key);
        return key;
    }
    if (auto key = t2_.pop_back()) {
        b2_.push_front(*key);
        return key;
    }
    const auto key = t1_.pop_back();
    if (key) {
        b1_.push_front(*key);
    }
    return key;
}

InsertOutcome ArcPolicy::on_insert(Key key) {
    InsertOutcome outcome;
    const bool full = size() >= capacity_;

    if (b1_.contains(key)) {  // recency list was too small: grow its target
        const std::size_t delta = std::max<std::size_t>(1, b2_.size() / b1_.size());
        p_ = std::min(capacity_, p_ + delta);
        b1_.erase(key);
        if (full) {
            outcome.evicted = replace(false);
        }
        t2_.push_front(key);
        return outcome;
    }
    if (b2_.contains(key)) {  // frequency list was too small: shrink the recency target
        const std::size_t delta = std::max<std::size_t>(1, b1_.size() / b2_.size());
        p_ = p_ > delta ? p_ - delta : 0;
        b2_.erase(key);
        if (full) {
            outcome.evicted = replace(true);
        }
        t2_.push_front(key);
        return outcome;
    }

    const std::size_t l1 = t1_.size() + b1_.size();
    if (l1 >= capacity_) {
        if (t1_.size() < capacity_) {
            b1_.pop_back();
            if (full) {
                outcome.evicted = replace(false);
            }
        } else {
            outcome.evicted = t1_.pop_back();  // b1 is empty: drop without a ghost
        }
    } else {
        const std::size_t total = l1 + t2_.size() + b2_.size();
        if (total >= capacity_) {
            if (total >= 2 * capacity_) {
                b2_.pop_back();
            }
            if (full) {
                outcome.evicted = replace(false);
            }
        }
    }
    t1_.push_front(key);
    return outcome;
}

void ArcPolicy::on_remove(Key key) {
    if (!t1_.erase(key)) {
        t2_.erase(key);
    }
}

// ---------------------------------------------------------------- W-TinyLFU

namespace {

std::size_t window_size_for(std::size_t capacity, double ratio) {
    if (!(ratio > 0.0 && ratio < 1.0)) {
        throw std::invalid_argument("window ratio must be in (0, 1)");
    }
    require_capacity(capacity);
    const auto window =
        static_cast<std::size_t>(std::llround(static_cast<double>(capacity) * ratio));
    return std::clamp<std::size_t>(window, 1, capacity);
}

}  // namespace

WTinyLfuPolicy::WTinyLfuPolicy(std::size_t capacity, double window_ratio)
    : capacity_(capacity),
      window_capacity_(window_size_for(capacity, window_ratio)),
      main_(capacity - window_capacity_, 0.8),
      sketch_(capacity) {}

void WTinyLfuPolicy::on_hit(Key key) {
    sketch_.increment(key);
    if (!window_.touch(key)) {
        main_.on_hit(key);
    }
}

InsertOutcome WTinyLfuPolicy::on_insert(Key key) {
    window_.push_front(key);
    if (window_.size() <= window_capacity_) {
        return {};
    }
    const Key candidate = *window_.pop_back();
    if (main_.size() < main_.capacity()) {
        main_.add_to_probation(candidate);
        return {};
    }
    const auto victim = main_.victim();
    if (victim && sketch_.estimate(candidate) > sketch_.estimate(*victim)) {
        main_.remove(*victim);
        main_.add_to_probation(candidate);
        ++admissions_;
        return {true, victim};
    }
    ++rejections_;
    return {true, candidate};
}

void WTinyLfuPolicy::on_remove(Key key) {
    if (!window_.erase(key)) {
        main_.remove(key);
    }
}

}  // namespace pcc
