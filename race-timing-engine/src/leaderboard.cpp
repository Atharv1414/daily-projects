#include "rt/leaderboard.hpp"

#include <algorithm>
#include <bit>
#include <cstddef>
#include <map>
#include <string>
#include <vector>

namespace rt {

RankIndex::RankIndex(Millis span, Millis bucket) : bucket_(bucket > 0 ? bucket : 1) {
    const auto needed = static_cast<std::size_t>((span + bucket_ - 1) / bucket_) + 1;
    buckets_ = std::bit_ceil(needed);
    tree_.assign(buckets_ + 1, 0);
}

std::size_t RankIndex::bucket_of(Millis duration) const {
    if (duration <= 0) {
        return 0;
    }
    const auto index = static_cast<std::size_t>(duration / bucket_);
    return std::min(index, buckets_ - 1);
}

void RankIndex::add(Millis duration) {
    for (std::size_t index = bucket_of(duration) + 1; index <= buckets_;
         index += index & (~index + 1)) {
        ++tree_[index];
    }
    ++count_;
}

std::size_t RankIndex::ahead_of(Millis duration) const {
    // Everything in a strictly earlier bucket is ahead. Times inside the same bucket count as a
    // tie, and athletics gives tied runners the same place, so the bucket itself is not counted.
    std::size_t total = 0;
    for (std::size_t index = bucket_of(duration); index > 0; index -= index & (~index + 1)) {
        total += tree_[index];
    }
    return total;
}

Millis RankIndex::time_at_place(std::size_t place) const {
    if (place == 0 || place > count_) {
        return -1;
    }
    // Walk down the tree: the classic Fenwick search for the smallest prefix whose sum reaches
    // the wanted place, in one pass rather than a binary search with a prefix sum each step.
    std::size_t index = 0;
    std::size_t remaining = place;
    for (std::size_t step = buckets_; step > 0; step >>= 1U) {
        if (index + step <= buckets_ && tree_[index + step] < remaining) {
            index += step;
            remaining -= tree_[index];
        }
    }
    return static_cast<Millis>(index) * bucket_;
}

Leaderboard::Placing Leaderboard::add(const Entrant& entrant, const Result& result) {
    Placing placing;
    placing.bib = entrant.bib;
    placing.name = entrant.name;
    placing.club = entrant.club;
    placing.category = entrant.category;
    placing.chip_time = result.chip_time;
    placing.gun_time = result.gun_time;
    placing.provisional = result.provisional;

    overall_.add(result.chip_time);
    auto category = by_category_.try_emplace(entrant.category).first;
    category->second.add(result.chip_time);

    placing.overall = overall_.place(result.chip_time);
    placing.in_category = category->second.place(result.chip_time);
    entries_.push_back(placing);
    return placing;
}

std::vector<Leaderboard::Placing> Leaderboard::standings() const {
    std::vector<Placing> sorted = entries_;
    std::sort(sorted.begin(), sorted.end(), [](const Placing& left, const Placing& right) {
        if (left.chip_time != right.chip_time) {
            return left.chip_time < right.chip_time;
        }
        return left.bib < right.bib;
    });
    std::map<std::string, std::size_t> category_seen;
    for (std::size_t index = 0; index < sorted.size(); ++index) {
        sorted[index].overall = overall_.place(sorted[index].chip_time);
        sorted[index].in_category = ++category_seen[sorted[index].category];
    }
    return sorted;
}

std::vector<Leaderboard::Placing> Leaderboard::standings(const std::string& category) const {
    std::vector<Placing> all = standings();
    std::vector<Placing> filtered;
    for (const Placing& placing : all) {
        if (placing.category == category) {
            filtered.push_back(placing);
        }
    }
    return filtered;
}

std::vector<Leaderboard::TeamScore> Leaderboard::team_scores() const {
    const std::vector<Placing> ordered = standings();
    std::map<std::string, TeamScore> scores;
    for (const Placing& placing : ordered) {
        if (placing.club.empty()) {
            continue;
        }
        TeamScore& score = scores[placing.club];
        score.club = placing.club;
        if (score.scorers >= counters_) {
            continue;
        }
        score.places.push_back(placing.overall);
        score.points += placing.overall;
        ++score.scorers;
        score.complete = score.scorers == counters_;
    }

    std::vector<TeamScore> table;
    table.reserve(scores.size());
    for (auto& [club, score] : scores) {
        (void)club;
        table.push_back(score);
    }
    // An incomplete team cannot be placed, however fast its runners: the rules require a full
    // team to score. They are listed last so that the gap is visible rather than hidden.
    std::sort(table.begin(), table.end(), [](const TeamScore& left, const TeamScore& right) {
        if (left.complete != right.complete) {
            return left.complete;
        }
        if (left.points != right.points) {
            return left.points < right.points;
        }
        return left.club < right.club;
    });
    return table;
}

}  // namespace rt
