#include "bmm/wav.hpp"

#include <gtest/gtest.h>

#include <bit>
#include <filesystem>

#include "test_util.hpp"

namespace bmm {
namespace {

void put(std::vector<unsigned char>& out, std::uint32_t v, int bytes) {
    for (int i = 0; i < bytes; ++i) out.push_back(static_cast<unsigned char>(v >> (8 * i)));
}
void put(std::vector<unsigned char>& out, const std::string& text) {
    out.insert(out.end(), text.begin(), text.end());
}

std::vector<unsigned char> header(std::uint32_t format, std::uint32_t channels, std::uint32_t bits,
                                  std::uint32_t rate = 8000) {
    std::vector<unsigned char> w;
    put(w, "RIFF");
    put(w, 0, 4);
    put(w, "WAVE");
    put(w, "LIST");  // an odd-sized chunk before fmt, with its padding byte
    put(w, 3, 4);
    put(w, "abc");
    put(w, 0, 1);
    put(w, "fmt ");
    put(w, 16, 4);
    put(w, format, 2);
    put(w, channels, 2);
    put(w, rate, 4);
    put(w, 0, 4);
    put(w, 0, 2);
    put(w, bits, 2);
    put(w, "data");
    return w;
}

TEST(Wav, RoundTrips) {
    const Audio audio{8000, test::tone(440, 0.5)};
    const auto parsed = parse_wav(encode_wav(audio));
    ASSERT_TRUE(parsed) << parsed.error();
    ASSERT_EQ(parsed.value().samples.size(), audio.samples.size());
    for (std::size_t i = 0; i < audio.samples.size(); ++i) {
        EXPECT_NEAR(parsed.value().samples[i], audio.samples[i], 1e-4F);
    }
}

TEST(Wav, MixesFloatStereoToMonoAndSkipsUnknownChunks) {
    auto w = header(3, 2, 32);
    put(w, 16, 4);
    for (const float v : {0.5F, 0.1F, -1.0F, 1.0F}) put(w, std::bit_cast<std::uint32_t>(v), 4);
    const auto parsed = parse_wav(w);
    ASSERT_TRUE(parsed) << parsed.error();
    ASSERT_EQ(parsed.value().samples.size(), 2U);
    EXPECT_FLOAT_EQ(parsed.value().samples[0], 0.3F);
    EXPECT_FLOAT_EQ(parsed.value().samples[1], 0.0F);
}

TEST(Wav, UsesWhatACrashedRecorderLeft) {
    auto w = header(1, 1, 16);
    put(w, 0xFFFFFFFFU, 4);  // claims 4 GB
    put(w, 16384, 2);
    put(w, 0, 1);  // half a sample
    const auto parsed = parse_wav(w);
    ASSERT_TRUE(parsed) << parsed.error();
    ASSERT_EQ(parsed.value().samples.size(), 1U);
    EXPECT_FLOAT_EQ(parsed.value().samples[0], 0.5F);
}

TEST(Wav, ExplainsWhatItCannotRead) {
    EXPECT_FALSE(parse_wav({}));
    EXPECT_FALSE(parse_wav(std::vector<unsigned char>(100, 0)));
    auto bits24 = header(1, 1, 24);
    put(bits24, 0, 4);
    EXPECT_NE(parse_wav(bits24).error().find("24 bits"), std::string::npos);
    auto no_channels = header(1, 0, 16);
    put(no_channels, 0, 4);
    EXPECT_FALSE(parse_wav(no_channels));
}

TEST(Wav, EveryTruncationIsHandled) {
    const auto whole = encode_wav({8000, test::tone(440, 0.01)});
    for (std::size_t size = 0; size < whole.size(); ++size) {
        const auto parsed = parse_wav(std::span(whole).first(size));
        if (parsed) {
            EXPECT_LE(parsed.value().samples.size(), 80U);
        }
    }
}

TEST(Wav, LoadsAndConvertsTheSampleRate) {
    const auto path = std::filesystem::temp_directory_path() / "bmm_rate_test.wav";
    ASSERT_TRUE(save_wav(path, {16000, Samples(16000, 0.25F)}));
    const auto samples = load_for_analysis(path);
    std::filesystem::remove(path);
    ASSERT_TRUE(samples) << samples.error();
    EXPECT_EQ(samples.value().size(), 8000U);
    EXPECT_NEAR(samples.value()[4000], 0.25F, 0.002F);
    EXPECT_FALSE(load_for_analysis("/nowhere/at/all.wav"));
}

}  // namespace
}  // namespace bmm
