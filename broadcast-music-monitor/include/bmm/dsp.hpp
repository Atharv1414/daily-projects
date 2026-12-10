#pragma once

#include <span>

#include "bmm/core.hpp"
#include "bmm/rng.hpp"

namespace bmm {

/// Windowed-sinc resampling. `step` is how far to move through the input per output sample, so
/// step = 5.5125 converts 44.1 kHz to 8 kHz and step = 1.02 plays 2% fast. The cut-off follows
/// the lower of the two Nyquist limits, so downsampling does not alias.
[[nodiscard]] Samples resample(std::span<const float> input, double step);

[[nodiscard]] double rms(std::span<const float> signal);
/// Adds `other` (looped if shorter) at the given signal-to-noise ratio in decibels.
void mix_at_snr(std::span<float> signal, std::span<const float> other, double snr_db);
void add_white_noise(std::span<float> signal, double snr_db, Rng& rng);

/// What a station's processor does to music: tilt towards treble, heavy level compression, then
/// soft clipping.
void broadcast_chain(std::span<float> signal);
/// Band-limits to 300-3400 Hz, like a phone held up to a speaker.
void telephone_band(std::span<float> signal);

}  // namespace bmm
