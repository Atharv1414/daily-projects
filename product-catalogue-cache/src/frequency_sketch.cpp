#include "pcc/frequency_sketch.hpp"

#include <algorithm>
#include <bit>

#include "pcc/hash.hpp"

namespace pcc {
namespace {

constexpr std::uint64_t kSeeds[4] = {0xc3a5c85c97cb3127ULL, 0xb492b66fbe98f273ULL,
                                     0x9ae16a3b2f90404fULL, 0xcbf29ce484222325ULL};
constexpr std::size_t kCountersPerWord = 16;
constexpr std::uint64_t kHalfMask = 0x7777777777777777ULL;

}  // namespace

FrequencySketch::FrequencySketch(std::size_t expected_entries, bool use_doorkeeper)
    : width_(std::bit_ceil(std::max<std::size_t>(expected_entries, kCountersPerWord))),
      sample_size_(10 * width_),
      table_(kRows * width_ / kCountersPerWord, 0),
      use_doorkeeper_(use_doorkeeper),
      doorkeeper_(use_doorkeeper ? std::max<std::size_t>(64, width_ * 2) / 64 : 0, 0),
      doorkeeper_bits_(doorkeeper_.size() * 64) {}

std::size_t FrequencySketch::index_of(Key key, std::size_t row) const noexcept {
    return static_cast<std::size_t>(mix64(key ^ kSeeds[row])) & (width_ - 1);
}

std::uint32_t FrequencySketch::counter_at(std::size_t row, std::size_t index) const noexcept {
    const std::size_t word = row * (width_ / kCountersPerWord) + index / kCountersPerWord;
    const auto shift = static_cast<unsigned>((index % kCountersPerWord) * 4);
    return static_cast<std::uint32_t>((table_[word] >> shift) & 0xFU);
}

bool FrequencySketch::try_increment(std::size_t row, std::size_t index) noexcept {
    const std::size_t word = row * (width_ / kCountersPerWord) + index / kCountersPerWord;
    const auto shift = static_cast<unsigned>((index % kCountersPerWord) * 4);
    const std::uint64_t mask = 0xFULL << shift;
    if ((table_[word] & mask) == mask) {
        return false;  // saturated at 15
    }
    table_[word] += 1ULL << shift;
    return true;
}

bool FrequencySketch::doorkeeper_contains(Key key) const noexcept {
    for (std::size_t i = 0; i < 2; ++i) {
        const std::size_t bit =
            static_cast<std::size_t>(mix64(key + kSeeds[i + 2])) % doorkeeper_bits_;
        if ((doorkeeper_[bit / 64] & (1ULL << (bit % 64))) == 0) {
            return false;
        }
    }
    return true;
}

void FrequencySketch::doorkeeper_put(Key key) noexcept {
    for (std::size_t i = 0; i < 2; ++i) {
        const std::size_t bit =
            static_cast<std::size_t>(mix64(key + kSeeds[i + 2])) % doorkeeper_bits_;
        doorkeeper_[bit / 64] |= 1ULL << (bit % 64);
    }
}

void FrequencySketch::increment(Key key) noexcept {
    if (use_doorkeeper_ && !doorkeeper_contains(key)) {
        doorkeeper_put(key);
        if (++additions_ >= sample_size_) {
            reset();
        }
        return;
    }
    bool added = false;
    for (std::size_t row = 0; row < kRows; ++row) {
        added = try_increment(row, index_of(key, row)) || added;
    }
    if (added && ++additions_ >= sample_size_) {
        reset();
    }
}

std::uint32_t FrequencySketch::estimate(Key key) const noexcept {
    std::uint32_t best = kMaxCount;
    for (std::size_t row = 0; row < kRows; ++row) {
        best = std::min(best, counter_at(row, index_of(key, row)));
    }
    if (use_doorkeeper_ && doorkeeper_contains(key)) {
        best = std::min<std::uint32_t>(best + 1, kMaxCount + 1);
    }
    return best;
}

void FrequencySketch::reset() noexcept {
    for (auto& word : table_) {
        word = (word >> 1U) & kHalfMask;
    }
    std::fill(doorkeeper_.begin(), doorkeeper_.end(), 0);
    additions_ /= 2;
    ++resets_;
}

std::size_t FrequencySketch::memory_bytes() const noexcept {
    return (table_.size() + doorkeeper_.size()) * sizeof(std::uint64_t);
}

}  // namespace pcc
