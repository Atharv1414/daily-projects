#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <unordered_map>
#include <utility>
#include <vector>

#include "pcc/types.hpp"

namespace pcc {

/// Hierarchical timing wheel (Varghese and Lauck) for TTL expiry.
///
/// Four levels of 64 slots; level L slots each cover 64^L ticks, so the wheel spans 64^4 ticks
/// (about 46 hours at a 10 ms tick) before entries spill into an overflow list. Scheduling and
/// cancelling are O(1). Cancellation is lazy: the authoritative deadline lives in a map, and
/// stale slot entries are skipped when their slot is processed.
class TimerWheel {
  public:
    explicit TimerWheel(std::uint64_t tick_ms = 10, std::uint64_t start_ms = 0);

    /// Schedules (or reschedules) `key` to expire at `deadline_ms`.
    void schedule(Key key, std::uint64_t deadline_ms);
    /// Returns true if the key had a pending deadline.
    bool cancel(Key key);
    /// Moves time forward and returns the keys whose deadline has passed, in tick order.
    [[nodiscard]] std::vector<Key> advance(std::uint64_t now_ms);

    [[nodiscard]] std::size_t pending() const noexcept { return deadlines_.size(); }
    [[nodiscard]] std::uint64_t current_tick() const noexcept { return current_tick_; }

  private:
    static constexpr std::size_t kLevels = 4;
    static constexpr std::size_t kSlots = 64;
    static constexpr unsigned kBits = 6;
    using Slot = std::vector<std::pair<Key, std::uint64_t>>;  // (key, deadline tick)

    [[nodiscard]] std::uint64_t to_tick(std::uint64_t ms) const noexcept;
    void place(Key key, std::uint64_t deadline_tick);
    void cascade(std::size_t level, std::uint64_t tick);
    void collect(Slot& slot, std::vector<Key>& expired);

    std::uint64_t tick_ms_;
    std::uint64_t current_tick_;
    std::array<std::array<Slot, kSlots>, kLevels> wheels_{};
    Slot overflow_;
    Slot due_;  // deadlines at or before the current tick
    std::unordered_map<Key, std::uint64_t> deadlines_;
};

}  // namespace pcc
