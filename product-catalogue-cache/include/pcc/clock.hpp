#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>

namespace pcc {

/// Milliseconds on a monotonic timeline. Injected so tests can move time by hand.
class Clock {
  public:
    Clock() = default;
    Clock(const Clock&) = delete;
    Clock& operator=(const Clock&) = delete;
    Clock(Clock&&) = delete;
    Clock& operator=(Clock&&) = delete;
    virtual ~Clock() = default;
    [[nodiscard]] virtual std::uint64_t now_ms() const = 0;
};

class SteadyClock final : public Clock {
  public:
    [[nodiscard]] std::uint64_t now_ms() const override {
        return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                              std::chrono::steady_clock::now().time_since_epoch())
                                              .count());
    }
};

class ManualClock final : public Clock {
  public:
    explicit ManualClock(std::uint64_t start_ms = 0) : now_(start_ms) {}
    [[nodiscard]] std::uint64_t now_ms() const override {
        return now_.load(std::memory_order_acquire);
    }
    void advance(std::uint64_t ms) { now_.fetch_add(ms, std::memory_order_acq_rel); }

  private:
    std::atomic<std::uint64_t> now_;
};

}  // namespace pcc
