#include "bmm/constellation.hpp"

#include <algorithm>
#include <cmath>

namespace bmm {
namespace {

constexpr float kSilence = -9.0F;      ///< ln(magnitude) below this is treated as silence
constexpr std::uint32_t kBlock = 32;   ///< frames per density-control block, about one second
constexpr float kPreEmphasis = 0.90F;  ///< lifts treble so peaks are not all bass notes

/// Sliding maximum over +-reach in O(n) (van Herk / Gil-Werman): running maxima from the left and
/// right edge of fixed blocks, combined at each position.
void sliding_max(std::span<const float> in, std::size_t reach, std::vector<float>& out) {
    const std::size_t n = in.size();
    const std::size_t width = 2 * reach + 1;
    thread_local std::vector<float> left;
    thread_local std::vector<float> right;
    left.resize(n);
    right.resize(n);
    out.resize(n);
    for (std::size_t i = 0; i < n; ++i) {
        left[i] = i % width == 0 ? in[i] : std::max(left[i - 1], in[i]);
        const std::size_t j = n - 1 - i;
        right[j] = (j + 1) % width == 0 || j + 1 == n ? in[j] : std::max(right[j + 1], in[j]);
    }
    for (std::size_t i = 0; i < n; ++i) {
        const std::size_t lo = i >= reach ? i - reach : 0;
        const std::size_t hi = std::min(n - 1, i + reach);
        if (i < reach) {
            out[i] = left[hi];  // clipped at the left edge: the window lies in the first block
        } else if (lo / width == hi / width && lo % width != 0) {
            out[i] = right[lo];  // clipped at the right edge, inside the last block
        } else {
            out[i] = std::max(right[lo], left[hi]);
        }
    }
}

}  // namespace

ConstellationStream::ConstellationStream(PeakConfig config)
    : config_(config), fft_(kFrameSize), windowed_(kFrameSize), spectrum_(kBins + 1) {
    window_.reserve(kFrameSize);
    for (std::size_t i = 0; i < kFrameSize; ++i) {
        const double phase = 2.0 * kPi * static_cast<double>(i) / static_cast<double>(kFrameSize);
        window_.push_back(static_cast<float>(0.5 - 0.5 * std::cos(phase)));
    }
    ring_.resize(2 * config_.reach_frames + 1);
    for (auto& c : ring_) {
        c.level.assign(kBins, kSilence);
        c.row_max.assign(kBins, kSilence);
    }
}

void ConstellationStream::push(std::span<const float> audio, std::vector<Peak>& out) {
    for (const float s : audio) {
        pending_.push_back(s - kPreEmphasis * previous_sample_);
        previous_sample_ = s;
        if (pending_.size() == kFrameSize) {
            analyse_frame(out);
            pending_.erase(pending_.begin(), pending_.begin() + static_cast<std::ptrdiff_t>(kHop));
        }
    }
}

void ConstellationStream::analyse_frame(std::vector<Peak>& out) {
    for (std::size_t i = 0; i < kFrameSize; ++i) windowed_[i] = pending_[i] * window_[i];
    fft_.transform(windowed_, spectrum_);
    const std::uint32_t frame = frames_++;
    Column& now = column(frame);
    for (std::size_t b = 0; b < kBins; ++b) {
        const float power = std::norm(spectrum_[b]);
        now.level[b] = std::max(kSilence, 0.5F * std::log(power + 1e-12F));
    }
    sliding_max(now.level, config_.reach_bins, now.row_max);
    if (frame >= config_.reach_frames) {
        pick(picked_++, frame, out);
    }
}

void ConstellationStream::pick(std::uint32_t centre, std::uint32_t newest, std::vector<Peak>& out) {
    if (centre >= block_start_ + kBlock) flush_block(out);
    const Column& mid = column(centre);
    const auto reach = static_cast<std::uint32_t>(config_.reach_frames);
    const std::uint32_t first = centre >= reach ? centre - reach : 0;
    const std::uint32_t last = std::min(newest, centre + reach);
    for (std::size_t b = std::max<std::size_t>(1, config_.lowest_bin); b + 1 < kBins; ++b) {
        const float level = mid.level[b];
        if (level <= kSilence + 1.0F || level < mid.row_max[b]) continue;
        bool wins = true;
        for (std::uint32_t f = first; f <= last && wins; ++f) {
            // Ties go to the earlier frame, so a perfectly steady tone gives one peak, not many.
            const float rival = column(f).row_max[b];
            wins = f < centre ? level > rival : level >= rival;
        }
        if (!wins) continue;
        // Fit a parabola through the peak and its neighbours to find the frequency between bins.
        const float l = mid.level[b - 1];
        const float r = mid.level[b + 1];
        const float curve = l - 2.0F * level + r;
        const float shift = curve < -1e-6F ? std::clamp(0.5F * (l - r) / curve, -0.5F, 0.5F) : 0.0F;
        block_.push_back({centre, static_cast<float>(b) + shift, level});
    }
}

void ConstellationStream::flush_block(std::vector<Peak>& out) {
    const std::size_t keep = config_.peaks_per_second;
    if (block_.size() > keep) {
        const auto cut = block_.begin() + static_cast<std::ptrdiff_t>(keep);
        std::ranges::nth_element(block_, cut, [](const Peak& a, const Peak& b) {
            if (a.level != b.level) return a.level > b.level;
            return a.frame != b.frame ? a.frame < b.frame : a.bin < b.bin;
        });
        block_.erase(cut, block_.end());
    }
    std::ranges::sort(block_, [](const Peak& a, const Peak& b) {
        return a.frame != b.frame ? a.frame < b.frame : a.bin < b.bin;
    });
    out.insert(out.end(), block_.begin(), block_.end());
    block_.clear();
    block_start_ += kBlock;
}

void ConstellationStream::finish(std::vector<Peak>& out) {
    while (picked_ < frames_) pick(picked_++, frames_ - 1, out);
    flush_block(out);
}

std::vector<Landmark> pair_peaks(std::span<const Peak> peaks, PairConfig config) {
    std::vector<Landmark> marks;
    marks.reserve(peaks.size() * config.fan_out);
    for (std::size_t i = 0; i < peaks.size(); ++i) {
        std::size_t paired = 0;
        for (std::size_t j = i + 1; j < peaks.size() && paired < config.fan_out; ++j) {
            const std::uint32_t gap = peaks[j].frame - peaks[i].frame;
            if (gap > config.max_gap) break;
            if (gap == 0 || std::abs(peaks[j].bin - peaks[i].bin) > config.max_bin_distance) {
                continue;
            }
            marks.push_back(
                {peaks[i].frame, peaks[i].bin, peaks[j].bin, static_cast<std::uint16_t>(gap)});
            ++paired;
        }
    }
    return marks;
}

std::uint32_t landmark_hash(const Landmark& mark, double speed) {
    // Played s times faster, every frequency is multiplied by s and every gap divided by s.
    const auto bin1 = std::lround(static_cast<double>(mark.bin1) / speed);
    const auto bin2 = std::lround(static_cast<double>(mark.bin2) / speed);
    const auto gap = std::lround(static_cast<double>(mark.gap) * speed);
    if (bin1 < 0 || bin1 > 511 || bin2 < 0 || bin2 > 511 || gap < 1 || gap > 63) return kNoHash;
    return (static_cast<std::uint32_t>(bin1) << 15U) | (static_cast<std::uint32_t>(bin2) << 6U) |
           static_cast<std::uint32_t>(gap);
}

std::vector<Peak> find_peaks(std::span<const float> audio, PeakConfig config) {
    ConstellationStream stream(config);
    std::vector<Peak> peaks;
    stream.push(audio, peaks);
    stream.finish(peaks);
    return peaks;
}

}  // namespace bmm
