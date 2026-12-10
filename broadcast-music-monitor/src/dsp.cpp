#include "bmm/dsp.hpp"

#include <algorithm>
#include <cmath>

namespace bmm {
namespace {

constexpr int kSincZeros = 12;
constexpr std::size_t kSincSteps = 512;  ///< table entries per zero crossing

/// sinc(x) * Hann window for x in [0, kSincZeros], linearly interpolated.
const std::vector<double>& sinc_table() {
    static const auto table = [] {
        std::vector<double> t(static_cast<std::size_t>(kSincZeros) * kSincSteps + 2, 0.0);
        t[0] = 1.0;
        for (std::size_t i = 1; i < t.size() - 2; ++i) {
            const double x = static_cast<double>(i) / static_cast<double>(kSincSteps);
            t[i] = std::sin(kPi * x) / (kPi * x) * (0.5 + 0.5 * std::cos(kPi * x / kSincZeros));
        }
        return t;
    }();
    return table;
}

double kernel(double x) {
    const double position = std::abs(x) * static_cast<double>(kSincSteps);
    const auto i = static_cast<std::size_t>(position);
    const auto& table = sinc_table();
    if (i + 1 >= table.size()) return 0.0;
    const double fraction = position - static_cast<double>(i);
    return table[i] + fraction * (table[i + 1] - table[i]);
}

/// Second-order section (RBJ cookbook), direct form I.
struct Biquad {
    double b0, b1, b2, a1, a2;
    double x1 = 0, x2 = 0, y1 = 0, y2 = 0;

    static Biquad pass(double hz, bool high) {
        const double w = 2.0 * kPi * hz / kSampleRate;
        const double alpha = std::sin(w) / (2.0 * std::numbers::sqrt2 / 2.0);
        const double c = std::cos(w);
        const double edge = high ? (1.0 + c) / 2.0 : (1.0 - c) / 2.0;
        const double a0 = 1.0 + alpha;
        return {edge / a0, (high ? -2.0 : 2.0) * edge / a0, edge / a0, -2.0 * c / a0,
                (1.0 - alpha) / a0};
    }
    float operator()(float in) {
        const double x = static_cast<double>(in);
        const double y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
        x2 = x1;
        x1 = x;
        y2 = y1;
        y1 = y;
        return static_cast<float>(y);
    }
};

}  // namespace

Samples resample(std::span<const float> input, double step) {
    if (input.empty() || !(step > 0.0)) return {};
    if (step == 1.0) return {input.begin(), input.end()};
    const double cutoff = std::min(1.0, 1.0 / step);
    const double reach = kSincZeros / cutoff;
    Samples output(static_cast<std::size_t>(static_cast<double>(input.size()) / step));
    const auto last = static_cast<std::ptrdiff_t>(input.size()) - 1;
    for (std::size_t n = 0; n < output.size(); ++n) {
        const double centre = static_cast<double>(n) * step;
        const auto from =
            std::max<std::ptrdiff_t>(0, static_cast<std::ptrdiff_t>(std::ceil(centre - reach)));
        const auto to = std::min(last, static_cast<std::ptrdiff_t>(std::floor(centre + reach)));
        double sum = 0.0;
        for (std::ptrdiff_t i = from; i <= to; ++i) {
            sum += static_cast<double>(input[static_cast<std::size_t>(i)]) *
                   kernel((static_cast<double>(i) - centre) * cutoff);
        }
        output[n] = static_cast<float>(sum * cutoff);
    }
    return output;
}

double rms(std::span<const float> signal) {
    if (signal.empty()) return 0.0;
    double sum = 0.0;
    for (const float s : signal) sum += static_cast<double>(s) * static_cast<double>(s);
    return std::sqrt(sum / static_cast<double>(signal.size()));
}

void mix_at_snr(std::span<float> signal, std::span<const float> other, double snr_db) {
    const double noise = rms(other);
    if (noise <= 0.0) return;
    const auto gain = static_cast<float>(rms(signal) / noise * std::pow(10.0, -snr_db / 20.0));
    for (std::size_t i = 0; i < signal.size(); ++i) signal[i] += gain * other[i % other.size()];
}

void add_white_noise(std::span<float> signal, double snr_db, Rng& rng) {
    const double level = rms(signal) * std::pow(10.0, -snr_db / 20.0);
    for (float& s : signal) s += static_cast<float>(level * rng.normal());
}

void broadcast_chain(std::span<float> signal) {
    float previous = 0.0F;
    double envelope = 0.05;
    for (float& s : signal) {
        const float tilted = s - 0.35F * previous;
        previous = s;
        const double level = std::abs(static_cast<double>(tilted));
        envelope += (level > envelope ? 0.01 : 0.0004) * (level - envelope);
        const double gain = std::pow(std::max(envelope, 0.01), -0.6) * 0.35;  // about 2.5:1
        s = static_cast<float>(std::tanh(static_cast<double>(tilted) * gain * 1.6));
    }
}

void telephone_band(std::span<float> signal) {
    Biquad high = Biquad::pass(300.0, true);
    Biquad low = Biquad::pass(3400.0, false);
    for (float& s : signal) s = low(high(s));
}

}  // namespace bmm
