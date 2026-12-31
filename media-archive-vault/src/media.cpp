#include "vault/media.hpp"

#include <algorithm>
#include <random>

namespace vault {

std::vector<std::uint8_t> synthetic_programme(const ProgrammeSpec& spec) {
    std::vector<std::uint8_t> out;
    if (spec.bytes == 0 || spec.frame_bytes == 0) {
        return out;
    }
    out.resize(spec.bytes, 0);
    std::mt19937_64 rng(spec.seed);
    const std::size_t frames = (spec.bytes + spec.frame_bytes - 1) / spec.frame_bytes;

    for (std::size_t frame = 0; frame < frames; ++frame) {
        const std::size_t offset = frame * spec.frame_bytes;
        const std::size_t length = std::min(spec.frame_bytes, spec.bytes - offset);
        const bool keyframe = spec.gop == 0 || frame % spec.gop == 0;

        if (keyframe) {
            // A keyframe: smooth bands with a little grain, as a picture would be.
            const auto base = static_cast<std::uint8_t>(rng() & 0xFFU);
            for (std::size_t i = 0; i < length; ++i) {
                const auto band = static_cast<std::uint8_t>((i / 512) & 0x1FU);
                const auto grain = static_cast<std::uint8_t>((rng() & 0x07U));
                out[offset + i] = static_cast<std::uint8_t>(base + band + grain);
            }
        } else {
            // A delta frame: mostly nothing, with a moving patch of change.
            const std::size_t patch = std::min<std::size_t>(length, 1U << 12);
            const std::size_t start =
                length <= patch ? 0 : static_cast<std::size_t>(rng() % (length - patch));
            for (std::size_t i = 0; i < patch; ++i) {
                out[offset + start + i] = static_cast<std::uint8_t>(rng() & 0xFFU);
            }
        }
    }
    return out;
}

}  // namespace vault
