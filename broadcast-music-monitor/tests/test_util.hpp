#pragma once

#include <cmath>
#include <span>
#include <vector>

#include "bmm/index.hpp"
#include "bmm/matcher.hpp"
#include "bmm/synth.hpp"

namespace bmm::test {

inline Samples tone(double hz, double seconds, double level = 0.5) {
    Samples out(seconds_to_samples(seconds));
    for (std::size_t i = 0; i < out.size(); ++i) {
        out[i] = static_cast<float>(
            level * std::sin(2.0 * kPi * hz * static_cast<double>(i) / kSampleRate));
    }
    return out;
}

/// A small catalogue, rendered and indexed once for the whole test program.
struct Library {
    std::vector<TrackSpec> specs = make_catalogue(11, 12, 30, 45, 0.25);
    std::vector<TrackSpec> outsiders = make_catalogue(99, 4, 30, 45, 0);
    std::vector<Samples> audio;
    FingerprintIndex index = make();

    static const Library& get() {
        static const Library library;
        return library;
    }

  private:
    FingerprintIndex make() {
        std::vector<TrackInfo> infos;
        audio.resize(specs.size());
        for (const auto& s : specs) infos.push_back(s.info);
        return FingerprintIndex::build(
                   std::move(infos),
                   [this](std::size_t i) { return audio[i] = render_track(specs[i]); }, 4)
            .value();
    }
};

inline std::span<const float> cut(const Samples& audio, double from, double seconds) {
    return std::span(audio).subspan(seconds_to_samples(from), seconds_to_samples(seconds));
}

}  // namespace bmm::test
