#include "pcc/timer_wheel.hpp"

#include <stdexcept>

namespace pcc {

TimerWheel::TimerWheel(std::uint64_t tick_ms, std::uint64_t start_ms) : tick_ms_(tick_ms) {
    if (tick_ms == 0) {
        throw std::invalid_argument("timer tick must be at least 1 ms");
    }
    current_tick_ = start_ms / tick_ms_;
}

std::uint64_t TimerWheel::to_tick(std::uint64_t ms) const noexcept {
    return (ms + tick_ms_ - 1) / tick_ms_;  // round up: never expire early
}

void TimerWheel::schedule(Key key, std::uint64_t deadline_ms) {
    const std::uint64_t tick = to_tick(deadline_ms);
    deadlines_[key] = tick;
    place(key, tick);
}

bool TimerWheel::cancel(Key key) { return deadlines_.erase(key) > 0; }

void TimerWheel::place(Key key, std::uint64_t deadline_tick) {
    if (deadline_tick <= current_tick_) {
        due_.emplace_back(key, deadline_tick);
        return;
    }
    const std::uint64_t delta = deadline_tick - current_tick_;
    for (std::size_t level = 0; level < kLevels; ++level) {
        const unsigned shift = kBits * static_cast<unsigned>(level + 1);
        if (delta < (std::uint64_t{1} << shift)) {
            const auto slot =
                static_cast<std::size_t>((deadline_tick >> (kBits * level)) & (kSlots - 1));
            wheels_[level][slot].emplace_back(key, deadline_tick);
            return;
        }
    }
    overflow_.emplace_back(key, deadline_tick);
}

void TimerWheel::collect(Slot& slot, std::vector<Key>& expired) {
    Slot entries;
    entries.swap(slot);
    for (const auto& [key, deadline] : entries) {
        const auto it = deadlines_.find(key);
        if (it == deadlines_.end() || it->second != deadline) {
            continue;  // cancelled or rescheduled: a stale entry
        }
        if (deadline <= current_tick_) {
            expired.push_back(key);
            deadlines_.erase(it);
        } else {
            place(key, deadline);
        }
    }
}

void TimerWheel::cascade(std::size_t level, std::uint64_t tick) {
    const auto index = static_cast<std::size_t>((tick >> (kBits * level)) & (kSlots - 1));
    Slot entries;
    entries.swap(wheels_[level][index]);
    for (const auto& [key, deadline] : entries) {
        const auto it = deadlines_.find(key);
        if (it != deadlines_.end() && it->second == deadline) {
            place(key, deadline);
        }
    }
}

std::vector<Key> TimerWheel::advance(std::uint64_t now_ms) {
    std::vector<Key> expired;
    const std::uint64_t target = now_ms / tick_ms_;
    collect(due_, expired);
    if (deadlines_.empty() && target > current_tick_) {
        current_tick_ = target;  // nothing pending: jump instead of walking empty ticks
        overflow_.clear();
        for (auto& level : wheels_) {
            for (auto& slot : level) {
                slot.clear();
            }
        }
        return expired;
    }
    while (current_tick_ < target) {
        ++current_tick_;
        const std::uint64_t t = current_tick_;
        if ((t & ((std::uint64_t{1} << (kBits * 3)) - 1)) == 0) {
            Slot far;
            far.swap(overflow_);
            for (const auto& [key, deadline] : far) {
                const auto it = deadlines_.find(key);
                if (it != deadlines_.end() && it->second == deadline) {
                    place(key, deadline);
                }
            }
        }
        for (std::size_t level = kLevels - 1; level >= 1; --level) {
            if ((t & ((std::uint64_t{1} << (kBits * level)) - 1)) == 0) {
                cascade(level, t);
            }
        }
        collect(wheels_[0][static_cast<std::size_t>(t & (kSlots - 1))], expired);
        collect(due_, expired);
        if (deadlines_.empty()) {
            current_tick_ = target;
            break;
        }
    }
    return expired;
}

}  // namespace pcc
