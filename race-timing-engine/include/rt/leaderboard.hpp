#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

#include "rt/clock.hpp"
#include "rt/model.hpp"

namespace rt {

/// Counts finishers by time, so that "how many are ahead of this time?" is a prefix sum.
///
/// A Fenwick tree over tenth-of-a-second buckets. Sorting the field for every enquiry is fine at
/// the end of the race and hopeless during it: 12,000 runners finishing over two hours, each
/// finish moving every position behind it, with a crowd refreshing the page. Insert and rank are
/// both logarithmic, and the structure takes the same memory whatever the field size.
class RankIndex {
  public:
    /// Buckets cover [0, span), rounded up to a power of two.
    explicit RankIndex(Millis span = 8 * kMillisPerHour, Millis bucket = 100);

    void add(Millis duration);
    /// How many recorded times are strictly faster. Ties share the better place, as in athletics.
    [[nodiscard]] std::size_t ahead_of(Millis duration) const;
    /// Place, counting from 1, under athletics tie rules.
    [[nodiscard]] std::size_t place(Millis duration) const { return ahead_of(duration) + 1; }
    [[nodiscard]] std::size_t size() const noexcept { return count_; }
    /// The duration at a given place, to the bucket. Used for cut-off lines ("top 100 qualify").
    [[nodiscard]] Millis time_at_place(std::size_t place) const;

  private:
    [[nodiscard]] std::size_t bucket_of(Millis duration) const;

    Millis bucket_;
    std::size_t buckets_;
    std::vector<std::uint32_t> tree_;
    std::size_t count_ = 0;
};

/// Live positions: overall, by category and by club, updated one finisher at a time.
class Leaderboard {
  public:
    struct Placing {
        BibNumber bib = 0;
        std::string name;
        std::string club;
        std::string category;
        Millis chip_time = 0;
        Millis gun_time = 0;
        std::size_t overall = 0;
        std::size_t in_category = 0;
        bool provisional = false;
    };

    /// Club scoring: the first `counters` runners of a club score their overall places, and the
    /// club with the lowest total wins, which is how cross-country and road team races work.
    struct TeamScore {
        std::string club;
        std::size_t points = 0;
        std::size_t scorers = 0;
        std::vector<std::size_t> places;
        bool complete = false;
    };

    explicit Leaderboard(std::size_t counters = 3) : counters_(counters) {}

    /// Adds a finisher. Later calls do not change the places already handed out, which is what a
    /// live feed needs: positions only ever appear, they do not shuffle.
    Placing add(const Entrant& entrant, const Result& result);

    /// Everyone added so far, fastest first, with places recomputed against the full field.
    [[nodiscard]] std::vector<Placing> standings() const;
    [[nodiscard]] std::vector<Placing> standings(const std::string& category) const;
    [[nodiscard]] std::vector<TeamScore> team_scores() const;
    [[nodiscard]] std::size_t finishers() const noexcept { return entries_.size(); }
    /// Place a given time would take if it finished now.
    [[nodiscard]] std::size_t place_for(Millis chip_time) const {
        return overall_.place(chip_time);
    }

  private:
    std::size_t counters_;
    RankIndex overall_;
    std::unordered_map<std::string, RankIndex> by_category_;
    std::vector<Placing> entries_;
};

}  // namespace rt
