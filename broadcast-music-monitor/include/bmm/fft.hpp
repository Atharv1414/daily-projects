#pragma once

#include <complex>
#include <cstddef>
#include <span>
#include <vector>

namespace bmm {

/// Forward FFT of a real signal whose length is a power of two. The even and odd samples are
/// packed into one complex signal of half the length, which halves the work. Tables are built
/// once; `transform` does not allocate. One object per thread.
class RealFft {
  public:
    explicit RealFft(std::size_t size);

    [[nodiscard]] std::size_t size() const { return size_; }
    /// Writes size / 2 + 1 bins. Throws std::invalid_argument when the spans have wrong lengths.
    void transform(std::span<const float> input, std::span<std::complex<float>> output);

  private:
    std::size_t size_;
    std::size_t half_;
    std::vector<std::size_t> reversed_;
    std::vector<std::complex<float>> twiddle_;  ///< for the half-length complex FFT
    std::vector<std::complex<float>> unpack_;   ///< for splitting the packed result
    std::vector<std::complex<float>> work_;
};

}  // namespace bmm
