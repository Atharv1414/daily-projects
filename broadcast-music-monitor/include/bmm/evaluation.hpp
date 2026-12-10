#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "bmm/band_baseline.hpp"
#include "bmm/matcher.hpp"
#include "bmm/synth.hpp"

namespace bmm {

struct Condition {
    std::string name;
    double seconds = 10;
    double white_noise_db = 1000;  ///< 1000 = none
    double speech_db = 1000;       ///< level of the music relative to a voice over it
    bool processed = false;        ///< broadcast compression and clipping
    bool telephone = false;
    double speed = 1.0;
};
[[nodiscard]] std::vector<Condition> standard_conditions();

struct Outcome {
    std::size_t clips = 0;
    std::size_t correct = 0;  ///< right recording
    std::size_t wrong = 0;    ///< a confident wrong answer: money to the wrong person
    double milliseconds = 0;  ///< mean time per clip
    [[nodiscard]] double accuracy() const {
        return clips == 0 ? 0.0 : static_cast<double>(correct) / static_cast<double>(clips);
    }
};

struct EvaluationRow {
    Condition condition;
    Outcome landmarks;         ///< at normal speed only
    Outcome landmarks_speeds;  ///< also searching +-4%
    Outcome baseline;
};

struct Thresholds {
    double landmark_score = 0;
    double landmark_score_speeds = 0;
    double baseline_correlation = 0;
};

class Evaluation {
  public:
    Evaluation(const std::vector<TrackSpec>& catalogue, const std::vector<TrackSpec>& outsiders,
               const FingerprintIndex& index, unsigned threads);

    /// Highest score reached by clips of recordings that are not in the catalogue.
    [[nodiscard]] Thresholds calibrate(std::uint64_t seed, std::size_t clips) const;
    [[nodiscard]] EvaluationRow run(const Condition& condition, std::uint64_t seed,
                                    std::size_t clips, const Thresholds& limits) const;
    /// False alarms on clips of recordings that are not in the catalogue.
    [[nodiscard]] EvaluationRow run_outsiders(std::uint64_t seed, std::size_t clips,
                                              const Thresholds& limits) const;

  private:
    const std::vector<TrackSpec>* catalogue_;
    const std::vector<TrackSpec>* outsiders_;
    const FingerprintIndex* index_;
    unsigned threads_;
    BandBaseline baseline_;
};

/// Cuts a clip from a recording and damages it as the condition says.
[[nodiscard]] Samples degraded_clip(const Samples& track, double start_seconds,
                                    const Condition& condition, std::uint64_t seed);

}  // namespace bmm
