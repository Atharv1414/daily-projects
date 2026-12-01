#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

#include "pcc/types.hpp"

namespace pcc {

/// Approximate access-frequency counter for TinyLFU admission.
///
/// A count-min sketch with four rows of 4-bit saturating counters, sixteen counters packed into
/// each 64-bit word. After `sample_size` increments every counter is halved ("aging"), so the
/// sketch forgets old popularity and follows shifts such as a flash sale ending. An optional
/// doorkeeper (a small Bloom filter) absorbs first sightings so one-hit wonders never touch the
/// main counters.
class FrequencySketch {
  public:
    static constexpr std::uint32_t kMaxCount = 15;

    explicit FrequencySketch(std::size_t expected_entries, bool use_doorkeeper = true);

    void increment(Key key) noexcept;
    [[nodiscard]] std::uint32_t estimate(Key key) const noexcept;

    [[nodiscard]] std::size_t width() const noexcept { return width_; }
    [[nodiscard]] std::size_t sample_size() const noexcept { return sample_size_; }
    [[nodiscard]] std::uint64_t resets() const noexcept { return resets_; }
    [[nodiscard]] std::size_t memory_bytes() const noexcept;

  private:
    [[nodiscard]] std::size_t index_of(Key key, std::size_t row) const noexcept;
    [[nodiscard]] std::uint32_t counter_at(std::size_t row, std::size_t index) const noexcept;
    bool try_increment(std::size_t row, std::size_t index) noexcept;
    [[nodiscard]] bool doorkeeper_contains(Key key) const noexcept;
    void doorkeeper_put(Key key) noexcept;
    void reset() noexcept;

    static constexpr std::size_t kRows = 4;
    std::size_t width_;        // counters per row, a power of two
    std::size_t sample_size_;  // increments between halvings
    std::size_t additions_{0};
    std::uint64_t resets_{0};
    std::vector<std::uint64_t> table_;  // kRows * width_ / 16 words
    bool use_doorkeeper_;
    std::vector<std::uint64_t> doorkeeper_;  // bitset
    std::size_t doorkeeper_bits_;
};

}  // namespace pcc
