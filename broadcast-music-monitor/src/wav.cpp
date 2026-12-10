#include "bmm/wav.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <fstream>
#include <iterator>
#include <string_view>

#include "bmm/dsp.hpp"

namespace bmm {
namespace {

constexpr std::uint16_t kFormatPcm = 1;
constexpr std::uint16_t kFormatFloat = 3;
constexpr std::uint16_t kFormatExtensible = 0xFFFE;

std::uint16_t u16(std::span<const unsigned char> b, std::size_t at) {
    return static_cast<std::uint16_t>(b[at] | (b[at + 1] << 8U));
}
std::uint32_t u32(std::span<const unsigned char> b, std::size_t at) {
    return u16(b, at) | (static_cast<std::uint32_t>(u16(b, at + 2)) << 16U);
}
bool tag(std::span<const unsigned char> b, std::size_t at, std::string_view name) {
    return std::equal(name.begin(), name.end(), b.begin() + static_cast<std::ptrdiff_t>(at),
                      [](char c, unsigned char u) { return static_cast<unsigned char>(c) == u; });
}

}  // namespace

Result<Audio> parse_wav(std::span<const unsigned char> bytes) {
    if (bytes.size() < 12 || !tag(bytes, 0, "RIFF") || !tag(bytes, 8, "WAVE")) {
        return Error{"not a WAV file (no RIFF/WAVE header)"};
    }
    std::uint16_t format = 0;
    std::uint16_t channels = 0;
    std::uint16_t bits = 0;
    Audio audio;
    for (std::size_t at = 12; at + 8 <= bytes.size();) {
        const std::size_t size = u32(bytes, at + 4);
        const std::size_t body = at + 8;
        const std::size_t available = bytes.size() - body;
        if (tag(bytes, at, "fmt ")) {
            if (size < 16 || available < size) return Error{"the fmt chunk is cut short"};
            format = u16(bytes, body);
            channels = u16(bytes, body + 2);
            audio.sample_rate = u32(bytes, body + 4);
            bits = u16(bytes, body + 14);
            if (format == kFormatExtensible && size >= 26) format = u16(bytes, body + 24);
        } else if (tag(bytes, at, "data")) {
            const bool pcm16 = format == kFormatPcm && bits == 16;
            const bool float32 = format == kFormatFloat && bits == 32;
            if (!pcm16 && !float32) {
                return Error{"only 16-bit PCM and 32-bit float WAV files are supported (format " +
                             std::to_string(format) + ", " + std::to_string(bits) + " bits)"};
            }
            if (channels == 0 || audio.sample_rate < 1000 || audio.sample_rate > 384000) {
                return Error{"the fmt chunk has an impossible channel count or sample rate"};
            }
            // A recorder that crashed leaves a data size larger than the file: use what is there.
            const std::size_t width = bits / 8U;
            const std::size_t frames = std::min(size, available) / (width * channels);
            audio.samples.reserve(frames);
            for (std::size_t f = 0; f < frames; ++f) {
                float sum = 0;
                for (std::size_t c = 0; c < channels; ++c) {
                    const std::size_t p = body + (f * channels + c) * width;
                    const float v =
                        pcm16 ? static_cast<float>(std::bit_cast<std::int16_t>(u16(bytes, p))) /
                                    32768.0F
                              : std::bit_cast<float>(u32(bytes, p));
                    sum += std::isfinite(v) ? v : 0.0F;
                }
                audio.samples.push_back(sum / static_cast<float>(channels));
            }
            return audio;
        }
        if (available < size) break;
        at = body + size + (size & 1U);  // chunks are padded to an even length
    }
    return Error{"the file has no data chunk"};
}

std::vector<unsigned char> encode_wav(const Audio& audio) {
    std::vector<unsigned char> out;
    out.reserve(44 + audio.samples.size() * 2);
    const auto put = [&out](std::uint32_t v, int bytes) {
        for (int i = 0; i < bytes; ++i) out.push_back(static_cast<unsigned char>(v >> (8 * i)));
    };
    const auto text = [&out](std::string_view s) { out.insert(out.end(), s.begin(), s.end()); };
    const auto data = static_cast<std::uint32_t>(audio.samples.size() * 2);
    text("RIFF");
    put(36 + data, 4);
    text("WAVEfmt ");
    put(16, 4);
    put(kFormatPcm, 2);
    put(1, 2);
    put(audio.sample_rate, 4);
    put(audio.sample_rate * 2, 4);
    put(2, 2);
    put(16, 2);
    text("data");
    put(data, 4);
    for (const float s : audio.samples) {
        const auto v = static_cast<std::int16_t>(std::lround(std::clamp(s, -1.0F, 1.0F) * 32767));
        put(std::bit_cast<std::uint16_t>(v), 2);
    }
    return out;
}

Result<Samples> load_for_analysis(const std::filesystem::path& path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) return Error{"cannot open " + path.string()};
    const std::vector<unsigned char> bytes{std::istreambuf_iterator<char>(file), {}};
    auto audio = parse_wav(bytes);
    if (!audio) return Error{path.string() + ": " + audio.error()};
    if (audio.value().sample_rate == kSampleRate) return std::move(audio).value().samples;
    const double step = static_cast<double>(audio.value().sample_rate) / kSampleRate;
    return resample(audio.value().samples, step);
}

Result<std::size_t> save_wav(const std::filesystem::path& path, const Audio& audio) {
    const auto bytes = encode_wav(audio);
    std::ofstream file(path, std::ios::binary);
    for (const unsigned char b : bytes) file.put(static_cast<char>(b));
    file.flush();
    if (!file) return Error{"cannot write " + path.string()};
    return bytes.size();
}

}  // namespace bmm
