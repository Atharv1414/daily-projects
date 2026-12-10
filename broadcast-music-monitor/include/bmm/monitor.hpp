#pragma once

#include <cstdint>
#include <deque>
#include <span>
#include <string>
#include <vector>

#include "bmm/broadcast.hpp"
#include "bmm/matcher.hpp"

namespace bmm {

/// One continuous use of a recording on air.
struct Play {
    std::uint32_t track = 0;
    double start = 0;  ///< seconds into the broadcast
    double end = 0;
    double track_position = 0;  ///< seconds into the recording at `start`
    double speed = 1.0;
    double score = 0;         ///< best window
    std::uint32_t votes = 0;  ///< over all windows
    [[nodiscard]] double seconds() const { return end - start; }
};

struct MonitorConfig {
    std::uint32_t window = 192;       ///< frames per query, about 6 seconds
    std::uint32_t hop = 64;           ///< a query every 2 seconds
    std::uint32_t max_silence = 480;  ///< join across gaps up to 15 seconds (presenter talking)
    double drift = 6;                 ///< frames an alignment may move between windows
    double min_seconds = 5;
    std::size_t tracks_per_window = 2;  ///< both sides of a crossfade
};

/// Turns a live feed into a play log. Feed audio in chunks of any size; memory is bounded by the
/// window and the plays themselves, not by the length of the recording.
class StationMonitor {
  public:
    explicit StationMonitor(const Matcher& matcher, MonitorConfig config = {});

    void push(std::span<const float> audio);
    /// Ends the recording and returns the plays in start order.
    [[nodiscard]] std::vector<Play> finish();
    [[nodiscard]] std::size_t queries() const { return queries_; }

  private:
    struct OpenPlay {
        Match latest;
        std::uint32_t latest_window = 0;
        std::uint32_t votes = 0;
        double score = 0;
        std::uint32_t first_window = 0;
        double first_position = 0;
        std::vector<std::uint32_t> support;  ///< broadcast frames with agreeing landmarks
    };

    void evaluate_ready(bool flushing);
    void evaluate(std::uint32_t start);
    void close(const OpenPlay& open);

    const Matcher* matcher_;
    MonitorConfig config_;
    ConstellationStream stream_;
    std::deque<Peak> peaks_;
    std::vector<OpenPlay> open_;
    std::vector<Play> closed_;
    std::uint32_t next_window_ = 0;
    double speed_hint_ = 1.0;
    std::size_t queries_ = 0;
};

/// Drops a play when most of it overlaps a stronger one: one stretch of audio, one payment.
[[nodiscard]] std::vector<Play> resolve_overlaps(std::vector<Play> plays);

struct LogQuality {
    std::size_t true_plays = 0;  ///< catalogue plays of at least 5 seconds
    std::size_t logged = 0;
    std::size_t correct = 0;  ///< right recording, overlapping the true play by half or more
    double median_start_error = 0;
    double median_end_error = 0;
    [[nodiscard]] double recall() const;
    [[nodiscard]] double precision() const;
};
[[nodiscard]] LogQuality compare_with_truth(std::span<const Play> log,
                                            std::span<const TruePlay> truth);

[[nodiscard]] std::string play_log_csv(const std::string& station, std::span<const Play> plays,
                                       const std::vector<TrackInfo>& tracks);

}  // namespace bmm
