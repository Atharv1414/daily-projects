#include "pvs/quantizer.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pvs {

ScalarQuantizer ScalarQuantizer::fit(const VectorSet& vectors) {
    std::vector<float> sample;
    const auto& raw = vectors.raw();
    if (raw.empty()) {
        return {};
    }
    constexpr std::size_t kMaxSample = 200'000;
    // An odd stride visits every dimension instead of the same few again and again.
    const std::size_t stride = (raw.size() / kMaxSample) | 1U;
    for (std::size_t i = 0; i < raw.size(); i += stride) {
        sample.push_back(raw[i]);
    }
    const auto at_fraction = [&sample](double fraction) {
        const auto index =
            static_cast<std::ptrdiff_t>(static_cast<double>(sample.size() - 1) * fraction);
        std::nth_element(sample.begin(), sample.begin() + index, sample.end());
        return sample[static_cast<std::size_t>(index)];
    };
    const float low = at_fraction(0.001);
    const float high = at_fraction(0.999);
    const float step = (high - low) / 255.0F;
    return step > 0.0F ? ScalarQuantizer{low, step} : ScalarQuantizer{};
}

void ScalarQuantizer::encode(std::span<const float> v, std::span<std::uint8_t> out) const noexcept {
    for (std::size_t i = 0; i < v.size(); ++i) {
        const float level = std::round((v[i] - low_) / step_);
        out[i] = static_cast<std::uint8_t>(std::clamp(level, 0.0F, 255.0F));
    }
}

std::uint32_t squared_l2_codes(const std::uint8_t* a, const std::uint8_t* b,
                               std::size_t dim) noexcept {
    std::uint32_t total = 0;
    for (std::size_t i = 0; i < dim; ++i) {
        const int diff = static_cast<int>(a[i]) - static_cast<int>(b[i]);
        total += static_cast<std::uint32_t>(diff * diff);
    }
    return total;
}

void CodeSet::put(NodeId slot, std::span<const float> v) {
    const std::size_t offset = slot * dim_;
    if (v.size() != dim_ || offset > codes_.size()) {
        throw std::invalid_argument("bad slot or vector dimension");
    }
    if (offset == codes_.size()) {
        codes_.resize(offset + dim_);
    }
    quantizer_.encode(v, std::span(codes_).subspan(offset, dim_));
}

}  // namespace pvs
