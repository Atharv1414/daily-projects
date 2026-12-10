#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "bmm/core.hpp"
#include "bmm/index.hpp"

namespace bmm {

/// A recording is a composition (key, chords, tunes, beat) played by a performance (tempo,
/// instruments, timing). Re-recordings share the composition seed, so the same song exists in two
/// versions that must be told apart because different people are paid for them.
struct TrackSpec {
    TrackInfo info;
    std::uint64_t composition = 0;
    std::uint64_t performance = 0;
    double seconds = 0;
};

/// `rerecordings` is the share of tracks that are a new recording of an earlier one.
[[nodiscard]] std::vector<TrackSpec> make_catalogue(std::uint64_t seed, std::size_t tracks,
                                                    double min_seconds = 100,
                                                    double max_seconds = 200,
                                                    double rerecordings = 0.1);
/// The same spec always gives the same audio. Rendering is independent per track.
[[nodiscard]] Samples render_track(const TrackSpec& spec);
/// Voice-like sound: a pulse train through moving formants, with syllables and pauses.
[[nodiscard]] Samples render_speech(std::uint64_t seed, double seconds);

}  // namespace bmm
