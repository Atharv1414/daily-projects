#include "bmm/broadcast.hpp"

#include <algorithm>
#include <cmath>
#include <span>

#include "bmm/dsp.hpp"
#include "bmm/rng.hpp"

namespace bmm {
namespace {

/// Adds `clip` at `at` with linear fades, as a presenter moves the faders.
void mix_in(std::span<float> out, std::span<const float> clip, std::size_t at, double fade_in,
            double fade_out, float level) {
    const double in = std::max(1.0, fade_in * kSampleRate);
    const double tail = std::max(1.0, fade_out * kSampleRate);
    for (std::size_t i = 0; i < clip.size() && at + i < out.size(); ++i) {
        const double gain = std::min(
            {1.0, static_cast<double>(i) / in, static_cast<double>(clip.size() - i) / tail});
        out[at + i] += level * static_cast<float>(gain) * clip[i];
    }
}

/// A few songs get most of the plays: rank r is chosen with weight 1 / (r + 4).
std::size_t chart_pick(std::size_t n, Rng& rng) {
    const double low = std::log(4.0);
    const double high = std::log(static_cast<double>(n) + 4.0);
    const double rank = std::exp(rng.uniform(low, high)) - 4.0;
    return std::min(n - 1, static_cast<std::size_t>(std::max(0.0, rank)));
}

}  // namespace

Broadcast make_broadcast(std::string station, std::uint64_t seed,
                         const std::vector<TrackSpec>& catalogue,
                         const std::vector<TrackSpec>& unknown, BroadcastConfig config) {
    Rng rng(seed ^ 0xB40ADCA57ULL);
    Broadcast show;
    show.station = std::move(station);
    show.audio.assign(seconds_to_samples(config.seconds), 0.0F);
    const std::span<float> air(show.audio);

    for (double now = 0.0; now < config.seconds - 20.0;) {
        if (rng.chance(0.28)) {
            const double length = rng.uniform(12, 50);
            const std::size_t at = seconds_to_samples(now);
            mix_in(air, render_speech(rng.next(), length), at, 0.05, 0.05, 1.0F);
            if (!unknown.empty() && rng.chance(0.5)) {  // an advert or jingle with a music bed
                Samples bed = render_track(unknown[rng.index(unknown.size())]);
                bed.resize(std::min(bed.size(), seconds_to_samples(length)));
                mix_in(air, bed, at, 0.2, 0.5, 0.25F);
            }
            now += length;
            continue;
        }
        const bool is_unknown = !unknown.empty() && rng.chance(config.unknown_share);
        const std::size_t choice =
            is_unknown ? rng.index(unknown.size()) : chart_pick(catalogue.size(), rng);
        const TrackSpec& spec = is_unknown ? unknown[choice] : catalogue[choice];
        const Samples full = render_track(spec);
        const double skip = rng.chance(0.3) ? rng.uniform(0, 12) : 0.0;
        const double share = rng.chance(0.6) ? rng.uniform(0.9, 1.0) : rng.uniform(0.35, 0.9);
        const std::size_t from = seconds_to_samples(skip);
        const auto length =
            static_cast<std::size_t>(static_cast<double>(full.size() - from) * share);
        const Samples heard = resample(std::span(full).subspan(from, length), config.speed);
        const double seconds = static_cast<double>(heard.size()) / kSampleRate;
        const double fade = rng.uniform(0.5, 5.0);
        const std::size_t at = seconds_to_samples(now);
        mix_in(air, heard, at, 0.3, fade, 1.0F);

        TruePlay play;
        if (!is_unknown) play.track = static_cast<std::uint32_t>(choice);
        play.start = now;
        play.end = std::min(config.seconds, now + seconds);
        play.track_position = skip;
        show.plays.push_back(play);

        if (rng.chance(config.talk_over_share)) {
            mix_in(air, render_speech(rng.next(), rng.uniform(4, 11)), at, 0.05, 0.05, 1.3F);
        }
        now += seconds - std::min(fade, seconds / 2);
    }
    broadcast_chain(air);
    add_white_noise(air, config.noise_db, rng);
    return show;
}

}  // namespace bmm
