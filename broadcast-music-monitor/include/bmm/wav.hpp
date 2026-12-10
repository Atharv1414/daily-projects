#pragma once

#include <filesystem>
#include <span>

#include "bmm/core.hpp"

namespace bmm {

struct Audio {
    std::uint32_t sample_rate = kSampleRate;
    Samples samples;  ///< mono, -1 to 1
};

/// Parses RIFF/WAVE bytes: 16-bit PCM or 32-bit float, any channel count (mixed down to mono).
/// Unknown chunks are skipped, sizes are checked before use.
[[nodiscard]] Result<Audio> parse_wav(std::span<const unsigned char> bytes);
[[nodiscard]] std::vector<unsigned char> encode_wav(const Audio& audio);

/// Reads a file and converts it to the 8 kHz the analyser works at.
[[nodiscard]] Result<Samples> load_for_analysis(const std::filesystem::path& path);
[[nodiscard]] Result<std::size_t> save_wav(const std::filesystem::path& path, const Audio& audio);

}  // namespace bmm
