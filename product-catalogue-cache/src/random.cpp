#include "pcc/random.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

#include "pcc/hash.hpp"

namespace pcc {
namespace {

constexpr std::uint64_t rotl(std::uint64_t x, int k) noexcept {
    return (x << static_cast<unsigned>(k)) | (x >> static_cast<unsigned>(64 - k));
}

}  // namespace

Rng::Rng(std::uint64_t seed) noexcept {
    std::uint64_t state = seed;
    for (auto& word : s_) {
        state += 0x9e3779b97f4a7c15ULL;
        word = mix64(state);
    }
}

std::uint64_t Rng::next() noexcept {
    const std::uint64_t result = rotl(s_[1] * 5U, 7) * 9U;
    const std::uint64_t t = s_[1] << 17U;
    s_[2] ^= s_[0];
    s_[3] ^= s_[1];
    s_[1] ^= s_[2];
    s_[0] ^= s_[3];
    s_[2] ^= t;
    s_[3] = rotl(s_[3], 45);
    return result;
}

double Rng::uniform() noexcept { return static_cast<double>(next() >> 11U) * 0x1.0p-53; }

std::uint64_t Rng::below(std::uint64_t bound) noexcept { return next() % bound; }

ZipfSampler::ZipfSampler(std::size_t n, double s) {
    if (n == 0) {
        throw std::invalid_argument("ZipfSampler needs at least one item");
    }
    if (!(s >= 0.0)) {
        throw std::invalid_argument("Zipf exponent must be non-negative");
    }
    cdf_.resize(n);
    double total = 0.0;
    for (std::size_t i = 0; i < n; ++i) {
        total += 1.0 / std::pow(static_cast<double>(i + 1), s);
        cdf_[i] = total;
    }
    for (auto& value : cdf_) {
        value /= total;
    }
    cdf_.back() = 1.0;
}

std::size_t ZipfSampler::sample(Rng& rng) const {
    const double u = rng.uniform();
    const auto it = std::upper_bound(cdf_.begin(), cdf_.end(), u);
    const auto index = static_cast<std::size_t>(it - cdf_.begin());
    return std::min(index, cdf_.size() - 1);
}

double ZipfSampler::probability(std::size_t rank) const {
    if (rank >= cdf_.size()) {
        return 0.0;
    }
    return rank == 0 ? cdf_[0] : cdf_[rank] - cdf_[rank - 1];
}

}  // namespace pcc
