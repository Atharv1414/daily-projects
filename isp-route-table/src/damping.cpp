#include "rte/damping.hpp"

#include <algorithm>
#include <cmath>

namespace rte {

double DampingConfig::max_penalty() const noexcept {
    return reuse_threshold * std::exp2(max_suppress_seconds / half_life_seconds);
}

void FlapDamper::decay(State& state, double now) const noexcept {
    const double elapsed = std::max(0.0, now - state.updated);
    state.penalty *= std::exp2(-elapsed / config_.half_life_seconds);
    // The suppressed flag is cleared only by collect_reusable, so the RIB gets
    // told and re-runs best-path selection for the prefix.
    state.updated = std::max(state.updated, now);
}

bool FlapDamper::add_penalty(const Key& key, double amount, double now) {
    if (!config_.enabled) {
        return false;
    }
    auto& state = states_[key];
    decay(state, now);
    state.penalty = std::min(state.penalty + amount, config_.max_penalty());
    if (state.penalty >= config_.suppress_threshold) {
        state.suppressed = true;
    }
    return state.suppressed;
}

bool FlapDamper::record_withdraw(const Key& key, double now) {
    return add_penalty(key, config_.withdraw_penalty, now);
}

bool FlapDamper::record_change(const Key& key, double now) {
    return add_penalty(key, config_.attribute_change_penalty, now);
}

bool FlapDamper::is_suppressed(const Key& key, double now) {
    const auto it = states_.find(key);
    if (it == states_.end()) {
        return false;
    }
    decay(it->second, now);
    return it->second.suppressed;
}

double FlapDamper::penalty(const Key& key, double now) {
    const auto it = states_.find(key);
    if (it == states_.end()) {
        return 0.0;
    }
    decay(it->second, now);
    return it->second.penalty;
}

std::vector<FlapDamper::Key> FlapDamper::collect_reusable(double now) {
    std::vector<Key> reusable;
    for (auto it = states_.begin(); it != states_.end();) {
        decay(it->second, now);
        if (it->second.suppressed && it->second.penalty < config_.reuse_threshold) {
            it->second.suppressed = false;
            reusable.push_back(it->first);
        }
        if (!it->second.suppressed && it->second.penalty < config_.reuse_threshold / 2.0) {
            it = states_.erase(it);
        } else {
            ++it;
        }
    }
    return reusable;
}

std::size_t FlapDamper::suppressed_count() const noexcept {
    return static_cast<std::size_t>(std::count_if(
        states_.begin(), states_.end(), [](const auto& kv) { return kv.second.suppressed; }));
}

}  // namespace rte
