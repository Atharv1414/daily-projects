#include "disclosure/minhash.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

#include "disclosure/parallel.hpp"
#include "disclosure/text.hpp"

namespace disclosure {
namespace {

constexpr std::uint32_t kEmpty = std::numeric_limits<std::uint32_t>::max();
constexpr std::size_t kSlots = std::tuple_size_v<Signature>;

std::uint32_t low_bits(std::uint64_t value) noexcept {
    // One value is reserved to mean "empty".
    return std::min(static_cast<std::uint32_t>(value & 0xffffffffULL), kEmpty - 1);
}

}  // namespace

Signature one_permutation_signature(std::span<const std::uint64_t> items) noexcept {
    Signature slots;
    slots.fill(kEmpty);
    for (const auto item : items) {
        const auto mixed = combine(item, 0x51ed270b);
        auto& slot = slots[mixed >> 57];  // the top 7 bits choose one of 128
        slot = std::min(slot, low_bits(mixed));
    }
    if (items.empty()) return slots;
    const auto filled = slots;
    for (std::size_t i = 0; i < kSlots; ++i) {
        for (std::uint64_t attempt = 0; slots[i] == kEmpty; ++attempt) {
            slots[i] = filled[combine(i + 1, attempt) % kSlots];
        }
    }
    return slots;
}

Signature classic_signature(std::span<const std::uint64_t> items) noexcept {
    Signature slots;
    slots.fill(kEmpty);
    for (const auto item : items) {
        for (std::size_t i = 0; i < kSlots; ++i) {
            slots[i] = std::min(slots[i], low_bits(combine(item, i + 1)));
        }
    }
    return slots;
}

double estimate_similarity(const Signature& a, const Signature& b) noexcept {
    std::size_t same = 0;
    for (std::size_t i = 0; i < kSlots; ++i) same += a[i] == b[i] && a[i] != kEmpty ? 1U : 0U;
    return static_cast<double>(same) / static_cast<double>(kSlots);
}

double catch_probability(double similarity, Banding banding) noexcept {
    const auto band = std::pow(similarity, static_cast<double>(banding.rows));
    return 1.0 - std::pow(1.0 - band, static_cast<double>(banding.bands));
}

Banding choose_banding(double threshold, double target) {
    if (threshold <= 0.0 || threshold > 1.0 || target <= 0.0 || target >= 1.0) {
        throw std::invalid_argument("the threshold and target must be between 0 and 1");
    }
    for (std::size_t rows = 16; rows > 1; --rows) {
        const Banding banding{kSlots / rows, rows};
        if (catch_probability(threshold, banding) >= target) return banding;
    }
    return {kSlots, 1};
}

std::vector<std::pair<std::uint32_t, std::uint32_t>> candidate_pairs(
    std::span<const Signature> signatures, Banding banding, unsigned threads) {
    using Pair = std::pair<std::uint32_t, std::uint32_t>;
    std::vector<std::vector<Pair>> found(banding.bands);
    const auto join_band = [&](std::size_t band) {
        std::vector<std::pair<std::uint64_t, std::uint32_t>> keys;
        for (std::uint32_t doc = 0; doc < signatures.size(); ++doc) {
            const auto& signature = signatures[doc];
            if (signature[0] == kEmpty) continue;  // nothing to compare
            std::uint64_t key = band;
            for (std::size_t r = 0; r < banding.rows; ++r) {
                key = combine(key, signature[band * banding.rows + r]);
            }
            keys.emplace_back(key, doc);
        }
        std::ranges::sort(keys);
        for (std::size_t i = 0; i < keys.size(); ++i) {
            for (auto j = i + 1; j < keys.size() && keys[j].first == keys[i].first; ++j) {
                found[band].emplace_back(keys[i].second, keys[j].second);
            }
        }
    };
    parallel_for(banding.bands, threads, join_band, 1);
    std::vector<Pair> all;
    for (const auto& band : found) all.insert(all.end(), band.begin(), band.end());
    std::ranges::sort(all);
    const auto tail = std::ranges::unique(all);
    all.erase(tail.begin(), tail.end());
    return all;
}

}  // namespace disclosure
