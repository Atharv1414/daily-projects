#pragma once

#include <cstdint>
#include <span>
#include <vector>

#include "bmm/constellation.hpp"
#include "bmm/index.hpp"

namespace bmm {

struct Match {
    std::uint32_t track = 0;
    double position = 0;      ///< frame of the recording heard at query frame 0
    double speed = 1.0;       ///< 1.02 = played 2% fast
    std::uint32_t votes = 0;  ///< landmarks that agree on this alignment
    double score = 0;         ///< -log10 of the expected number of chance alignments this good
};

struct MatchConfig {
    /// Accept a match at or above this score. If votes were independent, 3 would mean one false
    /// alarm per thousand queries. Music repeats itself, so they are not: see `bmm eval`, which
    /// sets this from recordings that are not in the catalogue.
    double min_score = 54.0;
    std::uint32_t min_votes = 8;
    /// Hashes that occur more often than this say little and cost a lot; they are skipped.
    std::size_t max_postings = 4000;
    /// Speeds to try in order. The first one that gives an accepted match wins.
    std::vector<double> speeds = {1.0};
};

/// 1.0, then +-0.5%, +-1.0% ... out to `limit` (0.04 = 4%).
[[nodiscard]] std::vector<double> speed_grid(double limit);

/// Finds recordings whose landmarks line up with the query's at one constant time offset.
/// Holds no mutable state: one matcher can serve many threads.
class Matcher {
  public:
    explicit Matcher(const FingerprintIndex& index, MatchConfig config = {});

    /// The best alignment of each track, best first, without applying the thresholds.
    [[nodiscard]] std::vector<Match> candidates(std::span<const Landmark> query, double speed,
                                                std::size_t limit) const;
    /// Accepted matches at the first speed that gives one, up to `limit`. Landmark frames may
    /// start anywhere; `origin` is the query frame that positions refer to.
    [[nodiscard]] std::vector<Match> match(std::span<const Landmark> query, std::size_t limit = 1,
                                           std::uint32_t origin = 0, double speed_hint = 1.0) const;
    [[nodiscard]] std::vector<Match> identify(std::span<const float> audio,
                                              std::size_t limit = 1) const;

    /// Query frames whose landmarks support `match`: shows where in the query the music is.
    [[nodiscard]] std::vector<std::uint32_t> supporting_frames(std::span<const Landmark> query,
                                                               const Match& match,
                                                               std::uint32_t origin) const;

    [[nodiscard]] const MatchConfig& config() const { return config_; }
    [[nodiscard]] const FingerprintIndex& index() const { return *index_; }

  private:
    [[nodiscard]] bool accepted(const Match& m) const;

    const FingerprintIndex* index_;
    MatchConfig config_;
};

/// log10 P(X >= k) for X ~ Poisson(mean), from the leading term and a geometric bound on the rest.
[[nodiscard]] double log10_poisson_tail(std::uint32_t k, double mean);

}  // namespace bmm
