#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace pvs {

using NodeId = std::uint32_t;

/// Squared Euclidean distance. On unit vectors this ranks exactly like cosine similarity.
[[nodiscard]] float squared_l2(const float* a, const float* b, std::size_t dim) noexcept;

/// Scales `v` to unit length. Returns false (and leaves `v` alone) if it has no usable direction:
/// zero length, NaN or infinity.
[[nodiscard]] bool normalise(std::span<float> v) noexcept;

/// Fixed-dimension vectors stored back to back, addressed by slot number.
class VectorSet {
  public:
    explicit VectorSet(std::size_t dim);

    [[nodiscard]] std::size_t dim() const noexcept { return dim_; }
    [[nodiscard]] std::size_t size() const noexcept { return data_.size() / dim_; }
    [[nodiscard]] const float* row(NodeId id) const noexcept { return data_.data() + id * dim_; }
    [[nodiscard]] std::span<const float> view(NodeId id) const noexcept { return {row(id), dim_}; }
    [[nodiscard]] const std::vector<float>& raw() const noexcept { return data_; }

    void reserve(std::size_t rows) { data_.reserve(rows * dim_); }
    void push_back(std::span<const float> v);
    void assign(NodeId id, std::span<const float> v);

  private:
    std::size_t dim_;
    std::vector<float> data_;
};

}  // namespace pvs
