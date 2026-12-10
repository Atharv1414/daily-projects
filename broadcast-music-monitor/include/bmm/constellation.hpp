#pragma once

#include <complex>
#include <cstdint>
#include <span>
#include <vector>

#include "bmm/core.hpp"
#include "bmm/fft.hpp"

namespace bmm {

/// A local maximum of the spectrogram. Peaks are what is left of a recording after noise, EQ and
/// compression have changed everything else.
struct Peak {
    std::uint32_t frame = 0;
    float bin = 0;    ///< interpolated between FFT bins, so a speed change can be undone later
    float level = 0;  ///< natural log of the magnitude
    friend bool operator==(const Peak&, const Peak&) = default;
};

struct PeakConfig {
    std::size_t reach_frames = 6;       ///< a peak must win against +-6 frames (192 ms)
    std::size_t reach_bins = 10;        ///< ... and +-10 bins (78 Hz)
    std::size_t peaks_per_second = 32;  ///< the strongest peaks of each second are kept
    std::size_t lowest_bin = 8;         ///< ignore rumble below 62 Hz
};

/// Streaming spectrogram and peak picker. Memory use is fixed however long the recording is, and
/// the peaks do not depend on how the audio was split into chunks.
class ConstellationStream {
  public:
    explicit ConstellationStream(PeakConfig config = {});

    /// Feeds audio and appends the peaks that became final, in frame order.
    void push(std::span<const float> audio, std::vector<Peak>& out);
    /// Flushes what is left. Call once, at the end of the recording.
    void finish(std::vector<Peak>& out);

    [[nodiscard]] std::uint32_t frames_seen() const { return frames_; }
    /// Every peak before this frame has been emitted.
    [[nodiscard]] std::uint32_t frames_final() const { return block_start_; }

  private:
    struct Column {
        std::vector<float> level;
        std::vector<float> row_max;  ///< maximum of `level` over +-reach_bins
    };

    void analyse_frame(std::vector<Peak>& out);
    void pick(std::uint32_t centre, std::uint32_t newest, std::vector<Peak>& out);
    void flush_block(std::vector<Peak>& out);
    Column& column(std::uint32_t frame) { return ring_[frame % ring_.size()]; }

    PeakConfig config_;
    RealFft fft_;
    std::vector<float> window_;
    std::vector<float> pending_;
    std::vector<float> windowed_;
    std::vector<std::complex<float>> spectrum_;
    std::vector<Column> ring_;
    std::vector<Peak> block_;  ///< candidates in the current one-second block
    std::uint32_t frames_ = 0;
    std::uint32_t picked_ = 0;
    std::uint32_t block_start_ = 0;
    float previous_sample_ = 0;
};

/// Two nearby peaks. The pair (f1, f2, gap) is specific enough to look up, and the gap does not
/// depend on when the recording started.
struct Landmark {
    std::uint32_t frame = 0;
    float bin1 = 0;
    float bin2 = 0;
    std::uint16_t gap = 0;  ///< frames between the two peaks, 1 to 63
};

struct PairConfig {
    std::size_t fan_out = 6;
    std::uint32_t max_gap = 63;
    float max_bin_distance = 96;
};

inline constexpr std::uint32_t kHashBits = 24;  ///< 9 bits f1, 9 bits f2, 6 bits gap
inline constexpr std::uint32_t kNoHash = 0xFFFFFFFFU;

/// Pairs each peak with the next few in its target zone. Peaks must be in frame order.
[[nodiscard]] std::vector<Landmark> pair_peaks(std::span<const Peak> peaks, PairConfig config = {});

/// Hash of a landmark heard at `speed` times normal speed, mapped back to normal speed. Returns
/// kNoHash when it falls outside the range that can be stored.
[[nodiscard]] std::uint32_t landmark_hash(const Landmark& mark, double speed = 1.0);

/// Convenience for complete recordings.
[[nodiscard]] std::vector<Peak> find_peaks(std::span<const float> audio, PeakConfig config = {});

}  // namespace bmm
