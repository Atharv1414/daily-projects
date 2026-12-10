#include "bmm/band_baseline.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <complex>

#include "bmm/fft.hpp"

namespace bmm {

BandBaseline::Matrix BandBaseline::describe(std::span<const float> audio) {
    RealFft fft(kFrameSize);
    std::array<std::size_t, kBands + 1> edges{};
    for (std::size_t b = 0; b <= kBands; ++b) {  // 100 Hz to 3.9 kHz, equal ratios
        const double hz = 100.0 * std::pow(39.0, static_cast<double>(b) / kBands);
        edges[b] = static_cast<std::size_t>(std::lround(hz * kFrameSize / kSampleRate));
    }
    std::vector<float> frame(kFrameSize);
    std::vector<std::complex<float>> spectrum(kBins + 1);
    Matrix rows;
    for (std::size_t at = 0; at + kFrameSize <= audio.size(); at += kFrameSize) {
        for (std::size_t i = 0; i < kFrameSize; ++i) {
            const double phase = 2.0 * kPi * static_cast<double>(i) / kFrameSize;
            frame[i] = audio[at + i] * static_cast<float>(0.5 - 0.5 * std::cos(phase));
        }
        fft.transform(frame, spectrum);
        for (std::size_t b = 0; b < kBands; ++b) {
            float power = 1e-6F;
            for (std::size_t k = edges[b]; k < std::max(edges[b] + 1, edges[b + 1]); ++k) {
                power += std::norm(spectrum[k]);
            }
            rows.push_back(std::log(power));
        }
    }
    return rows;
}

void BandBaseline::add(std::span<const float> audio) { tracks_.push_back(describe(audio)); }

BandBaseline::Hit BandBaseline::best(std::span<const float> clip) const {
    Matrix query = describe(clip);
    const std::size_t rows = query.size() / kBands;
    Hit hit;
    if (rows < 2) return hit;
    // Remove each band's mean: that cancels any fixed equaliser the station applied.
    double query_energy = 0.0;
    for (std::size_t b = 0; b < kBands; ++b) {
        float sum = 0.0F;
        for (std::size_t r = 0; r < rows; ++r) sum += query[r * kBands + b];
        for (std::size_t r = 0; r < rows; ++r) {
            float& v = query[r * kBands + b];
            v -= sum / static_cast<float>(rows);
            query_energy += static_cast<double>(v * v);
        }
    }
    for (std::size_t t = 0; t < tracks_.size(); ++t) {
        const Matrix& ref = tracks_[t];
        const std::size_t length = ref.size() / kBands;
        for (std::size_t at = 0; at + rows <= length; ++at) {
            const float* window = ref.data() + at * kBands;
            std::array<float, kBands> sum{};
            std::array<float, kBands> squares{};
            std::array<float, kBands> cross{};
            for (std::size_t r = 0; r < rows; ++r) {
                for (std::size_t b = 0; b < kBands; ++b) {
                    const float v = window[r * kBands + b];
                    sum[b] += v;
                    squares[b] += v * v;
                    cross[b] += v * query[r * kBands + b];
                }
            }
            double energy = 0.0;
            double product = 0.0;
            for (std::size_t b = 0; b < kBands; ++b) {
                energy +=
                    static_cast<double>(squares[b] - sum[b] * sum[b] / static_cast<float>(rows));
                product += static_cast<double>(cross[b]);
            }
            const double scale = std::sqrt(std::max(1e-9, energy * query_energy));
            if (product / scale > hit.correlation) {
                hit = {static_cast<std::uint32_t>(t),
                       static_cast<double>(at * kFrameSize) / kSampleRate, product / scale};
            }
        }
    }
    return hit;
}

}  // namespace bmm
