#include "bmm/fft.hpp"

#include <bit>
#include <cmath>
#include <stdexcept>

#include "bmm/core.hpp"

namespace bmm {
namespace {

std::complex<float> unit(double turns) {
    const double angle = -2.0 * kPi * turns;
    return {static_cast<float>(std::cos(angle)), static_cast<float>(std::sin(angle))};
}

/// Plain complex product. operator* also handles NaN and infinity, which blocks vectorisation.
std::complex<float> mul(std::complex<float> a, std::complex<float> b) {
    return {a.real() * b.real() - a.imag() * b.imag(), a.real() * b.imag() + a.imag() * b.real()};
}

}  // namespace

RealFft::RealFft(std::size_t size) : size_(size), half_(size / 2) {
    if (size < 4 || !std::has_single_bit(size)) {
        throw std::invalid_argument("FFT size must be a power of two of at least 4");
    }
    reversed_.resize(half_);
    for (std::size_t i = 1; i < half_; ++i) {
        reversed_[i] = (reversed_[i / 2] / 2) | ((i & 1U) != 0 ? half_ / 2 : 0);
    }
    for (std::size_t k = 0; k < half_ / 2; ++k) {
        twiddle_.push_back(unit(static_cast<double>(k) / static_cast<double>(half_)));
    }
    for (std::size_t k = 0; k <= half_; ++k) {
        unpack_.push_back(unit(static_cast<double>(k) / static_cast<double>(size_)));
    }
    work_.resize(half_);
}

void RealFft::transform(std::span<const float> input, std::span<std::complex<float>> output) {
    if (input.size() != size_ || output.size() != half_ + 1) {
        throw std::invalid_argument("FFT buffers do not match the transform size");
    }
    for (std::size_t i = 0; i < half_; ++i) {
        work_[reversed_[i]] = {input[2 * i], input[2 * i + 1]};
    }
    for (std::size_t length = 2; length <= half_; length *= 2) {
        const std::size_t step = half_ / length;
        for (std::size_t start = 0; start < half_; start += length) {
            for (std::size_t k = 0; k < length / 2; ++k) {
                const auto odd = mul(work_[start + k + length / 2], twiddle_[k * step]);
                const auto even = work_[start + k];
                work_[start + k] = even + odd;
                work_[start + k + length / 2] = even - odd;
            }
        }
    }
    for (std::size_t k = 0; k <= half_; ++k) {
        const auto a = work_[k % half_];
        const auto b = std::conj(work_[(half_ - k) % half_]);
        const auto even = (a + b) * 0.5F;
        const auto diff = (a - b) * 0.5F;
        const std::complex<float> odd{diff.imag(), -diff.real()};  // diff / i
        output[k] = even + mul(odd, unpack_[k]);
    }
}

}  // namespace bmm
