#pragma once

/// A seeded stand-in for broadcast media, so the archive can be exercised on
/// gigabyte-scale input without shipping a gigabyte of video in the repository.
///
/// Real mezzanine video is neither random nor compressible to nothing: long runs
/// inside a frame, a strong keyframe every half second, and sparse differences in
/// between. The generator imitates that shape, which matters because a codec that
/// is accidentally tested only on random bytes hides alignment and run-length bugs.

#include <cstddef>
#include <cstdint>
#include <vector>

namespace vault {

struct ProgrammeSpec {
    std::uint64_t seed{1};
    std::size_t bytes{1U << 20};
    std::size_t frame_bytes{64U << 10};
    std::size_t gop{12};  // frames between keyframes
};

/// Deterministic for a given spec: the same seed gives byte-identical output on
/// every machine, which is what lets the tests assert exact checksums.
[[nodiscard]] std::vector<std::uint8_t> synthetic_programme(const ProgrammeSpec& spec);

}  // namespace vault
