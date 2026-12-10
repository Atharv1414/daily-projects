#include "bmm/dsp.hpp"

#include <gtest/gtest.h>

#include <complex>

#include "bmm/constellation.hpp"
#include "bmm/fft.hpp"
#include "test_util.hpp"

namespace bmm {
namespace {

class FftSize : public testing::TestWithParam<std::size_t> {};

TEST_P(FftSize, AgreesWithTheDefinition) {
    const std::size_t n = GetParam();
    Rng rng(n);
    std::vector<float> input(n);
    for (float& v : input) v = static_cast<float>(rng.uniform(-1, 1));
    std::vector<std::complex<float>> fast(n / 2 + 1);
    RealFft(n).transform(input, fast);
    for (std::size_t k = 0; k <= n / 2; ++k) {
        std::complex<double> slow;
        for (std::size_t i = 0; i < n; ++i) {
            const double turns = static_cast<double>(k * i % n) / static_cast<double>(n);
            slow += static_cast<double>(input[i]) * std::polar(1.0, -2.0 * kPi * turns);
        }
        EXPECT_NEAR(static_cast<double>(fast[k].real()), slow.real(), 2e-4) << "bin " << k;
        EXPECT_NEAR(static_cast<double>(fast[k].imag()), slow.imag(), 2e-4) << "bin " << k;
    }
}
INSTANTIATE_TEST_SUITE_P(PowersOfTwo, FftSize, testing::Values(4, 8, 64, 1024));

TEST(Fft, RejectsBadSizes) {
    EXPECT_THROW(RealFft(0), std::invalid_argument);
    EXPECT_THROW(RealFft(1000), std::invalid_argument);
    RealFft fft(8);
    std::vector<float> in(7);
    std::vector<std::complex<float>> out(5);
    EXPECT_THROW(fft.transform(in, out), std::invalid_argument);
}

double strongest_hz(std::span<const float> audio) {
    RealFft fft(8192);
    std::vector<std::complex<float>> out(4097);
    fft.transform(audio.first(8192), out);
    std::size_t best = 1;
    for (std::size_t k = 1; k < out.size(); ++k) {
        if (std::norm(out[k]) > std::norm(out[best])) best = k;
    }
    return static_cast<double>(best) * kSampleRate / 8192.0;
}

TEST(Resample, SpeedChangeMovesPitchAndLength) {
    const Samples a = test::tone(440, 2);
    const Samples fast = resample(a, 1.05);
    EXPECT_NEAR(static_cast<double>(fast.size()), static_cast<double>(a.size()) / 1.05, 1.0);
    EXPECT_NEAR(strongest_hz(fast), 462, 1.0);
    EXPECT_NEAR(rms(fast), rms(a), 0.01);
}

TEST(Resample, RemovesWhatWouldAlias) {
    // 3.5 kHz cannot be represented after halving the rate. It must vanish, not fold to 500 Hz.
    const Samples folded = resample(test::tone(3500, 1), 2.0);
    EXPECT_LT(rms(std::span(folded).subspan(100, folded.size() - 200)), 0.002);
}

TEST(Resample, HandlesEmptyAndNonsense) {
    EXPECT_TRUE(resample({}, 1.5).empty());
    EXPECT_TRUE(resample(test::tone(440, 0.1), 0.0).empty());
    EXPECT_TRUE(resample(test::tone(440, 0.1), -1.0).empty());
}

TEST(Mixing, NoiseArrivesAtTheRequestedLevel) {
    for (const double db : {-5.0, 0.0, 10.0}) {
        const Samples clean = test::tone(300, 2);
        Samples noisy = clean;
        Rng rng(3);
        add_white_noise(noisy, db, rng);
        for (std::size_t i = 0; i < noisy.size(); ++i) noisy[i] -= clean[i];
        EXPECT_NEAR(20 * std::log10(rms(clean) / rms(noisy)), db, 0.2);
    }
}

TEST(Mixing, TelephoneBandRemovesBassAndKeepsVoice) {
    Samples bass = test::tone(60, 1);
    Samples voice = test::tone(1000, 1);
    telephone_band(bass);
    telephone_band(voice);
    EXPECT_LT(rms(bass), 0.03);
    EXPECT_NEAR(rms(voice), rms(test::tone(1000, 1)), 0.02);
}

TEST(Mixing, BroadcastChainNarrowsTheDynamicRange) {
    Samples quiet = test::tone(500, 3, 0.05);
    Samples loud = test::tone(500, 3, 0.8);
    broadcast_chain(quiet);
    broadcast_chain(loud);
    const std::size_t settled = seconds_to_samples(2);
    const double ratio =
        rms(std::span(loud).subspan(settled)) / rms(std::span(quiet).subspan(settled));
    EXPECT_GT(ratio, 1.0);
    EXPECT_LT(ratio, 5.0);  // 16 to 1 before processing
}

}  // namespace
}  // namespace bmm
