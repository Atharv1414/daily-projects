#include "pvs/distance.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>

namespace pvs {

float squared_l2(const float* a, const float* b, std::size_t dim) noexcept {
    // Strict IEEE rules stop a compiler from reordering one running sum, so it can't vectorise it.
    // Sixteen independent sums make the reordering explicit and need no intrinsics or -ffast-math.
    constexpr std::size_t kLanes = 16;
    std::array<float, kLanes> lanes{};
    std::size_t i = 0;
    for (; i + kLanes <= dim; i += kLanes) {
        for (std::size_t lane = 0; lane < kLanes; ++lane) {
            const float diff = a[i + lane] - b[i + lane];
            lanes[lane] += diff * diff;
        }
    }
    float total = 0.0F;
    for (; i < dim; ++i) {
        const float diff = a[i] - b[i];
        total += diff * diff;
    }
    for (const float lane : lanes) {
        total += lane;
    }
    return total;
}

bool normalise(std::span<float> v) noexcept {
    double norm = 0.0;
    for (const float x : v) {
        norm += static_cast<double>(x) * static_cast<double>(x);
    }
    norm = std::sqrt(norm);
    if (!std::isfinite(norm) || norm < 1e-12) {
        return false;
    }
    for (float& x : v) {
        x = static_cast<float>(static_cast<double>(x) / norm);
    }
    return true;
}

VectorSet::VectorSet(std::size_t dim) : dim_(dim) {
    if (dim == 0) {
        throw std::invalid_argument("vector dimension must be positive");
    }
}

void VectorSet::push_back(std::span<const float> v) {
    if (v.size() != dim_) {
        throw std::invalid_argument("vector has the wrong dimension");
    }
    data_.insert(data_.end(), v.begin(), v.end());
}

void VectorSet::assign(NodeId id, std::span<const float> v) {
    if (v.size() != dim_ || id >= size()) {
        throw std::invalid_argument("bad slot or vector dimension");
    }
    std::copy(v.begin(), v.end(), data_.begin() + static_cast<std::ptrdiff_t>(id * dim_));
}

}  // namespace pvs
