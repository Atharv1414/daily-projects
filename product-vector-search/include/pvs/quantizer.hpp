#pragma once

#include <cstdint>
#include <span>
#include <vector>

#include "pvs/distance.hpp"

namespace pvs {

/// Scalar quantiser: one byte per dimension on a grid shared by all dimensions, which keeps the
/// distance between two codes proportional to the distance between the vectors they stand for.
class ScalarQuantizer {
  public:
    ScalarQuantizer() = default;

    /// Fits the grid to the central 99.8% of the values, so a few outliers don't waste the range.
    /// Values outside are clamped.
    static ScalarQuantizer fit(const VectorSet& vectors);
    ScalarQuantizer(float low, float step) noexcept : low_(low), step_(step) {}

    void encode(std::span<const float> v, std::span<std::uint8_t> out) const noexcept;
    [[nodiscard]] float decode(std::uint8_t code) const noexcept {
        return low_ + step_ * static_cast<float>(code);
    }
    [[nodiscard]] float low() const noexcept { return low_; }
    [[nodiscard]] float step() const noexcept { return step_; }

  private:
    float low_ = -1.0F;
    float step_ = 2.0F / 255.0F;
};

/// Squared distance between two codes, in grid steps. Exact integer arithmetic.
[[nodiscard]] std::uint32_t squared_l2_codes(const std::uint8_t* a, const std::uint8_t* b,
                                             std::size_t dim) noexcept;

/// Codes for a VectorSet, slot for slot.
class CodeSet {
  public:
    CodeSet(std::size_t dim, ScalarQuantizer quantizer) : dim_(dim), quantizer_(quantizer) {}

    [[nodiscard]] const std::uint8_t* row(NodeId id) const noexcept {
        return codes_.data() + id * dim_;
    }
    [[nodiscard]] std::size_t dim() const noexcept { return dim_; }
    [[nodiscard]] std::size_t bytes() const noexcept { return codes_.size(); }
    [[nodiscard]] const ScalarQuantizer& quantizer() const noexcept { return quantizer_; }

    /// Encodes `v` into `slot`, growing by one row when slot == size.
    void put(NodeId slot, std::span<const float> v);

  private:
    std::size_t dim_;
    ScalarQuantizer quantizer_;
    std::vector<std::uint8_t> codes_;
};

}  // namespace pvs
