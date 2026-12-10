#pragma once

#include <cstdint>
#include <functional>
#include <optional>
#include <string>
#include <vector>

#include "bmm/core.hpp"
#include "bmm/synth.hpp"

namespace bmm {

/// What really went out: the answer the monitor is marked against.
struct TruePlay {
    std::optional<std::uint32_t> track;  ///< empty when the recording is not in the catalogue
    double start = 0;                    ///< seconds into the broadcast
    double end = 0;
    double track_position = 0;  ///< seconds into the recording when it starts
};

struct Broadcast {
    std::string station;
    Samples audio;
    std::vector<TruePlay> plays;
};

struct BroadcastConfig {
    double seconds = 3600;
    double speed = 1.0;            ///< some stations play everything slightly fast
    double noise_db = 25;          ///< reception noise
    double unknown_share = 0.12;   ///< music that is not in the catalogue
    double talk_over_share = 0.6;  ///< songs whose introduction the presenter talks over
};

/// A synthetic radio programme: chart-weighted songs with crossfades, cut-off endings and
/// presenters talking over them, speech and adverts with music beds, then broadcast processing.
[[nodiscard]] Broadcast make_broadcast(std::string station, std::uint64_t seed,
                                       const std::vector<TrackSpec>& catalogue,
                                       const std::vector<TrackSpec>& unknown,
                                       BroadcastConfig config = {});

}  // namespace bmm
