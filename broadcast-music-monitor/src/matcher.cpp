#include "bmm/matcher.hpp"

#include <algorithm>
#include <cmath>

namespace bmm {
namespace {

/// Offsets are signed (the query may start before the recording does) and stored with a bias so
/// that votes sort by track, then offset, as plain integers.
constexpr std::int64_t kOffsetBias = std::int64_t{1} << 24;
/// Rounding and speed error spread one true alignment over neighbouring offsets.
constexpr std::int64_t kOffsetWindow = 2;

std::uint32_t scaled_frame(std::uint32_t frame, double speed) {
    return static_cast<std::uint32_t>(std::lround(static_cast<double>(frame) * speed));
}

}  // namespace

double log10_poisson_tail(std::uint32_t k, double mean) {
    const double n = static_cast<double>(k);
    if (k == 0 || n <= mean) return 0.0;
    if (mean <= 0.0) return -400.0;
    const double leading = n * std::log(mean) - mean - std::lgamma(n + 1.0);
    const double rest = -std::log1p(-mean / (n + 1.0));
    return std::min(0.0, (leading + rest) / std::numbers::ln10);
}

std::vector<double> speed_grid(double limit) {
    std::vector<double> speeds = {1.0};
    for (int step = 1; step * 0.005 <= limit + 1e-9; ++step) {
        speeds.push_back(1.0 + step * 0.005);
        speeds.push_back(1.0 - step * 0.005);
    }
    return speeds;
}

Matcher::Matcher(const FingerprintIndex& index, MatchConfig config)
    : index_(&index), config_(std::move(config)) {}

bool Matcher::accepted(const Match& m) const {
    return m.votes >= config_.min_votes && m.score >= config_.min_score;
}

std::vector<Match> Matcher::candidates(std::span<const Landmark> query, double speed,
                                       std::size_t limit) const {
    if (query.empty() || limit == 0) return {};
    const std::uint32_t base = query.front().frame;
    std::uint32_t span = 0;
    std::vector<std::uint64_t> votes;
    for (const Landmark& mark : query) {
        const std::uint32_t hash = landmark_hash(mark, speed);
        if (hash == kNoHash) continue;
        const auto postings = index_->find(hash);
        if (postings.size() > config_.max_postings) continue;
        const std::uint32_t at = scaled_frame(mark.frame - base, speed);
        span = std::max(span, at);
        for (const Posting p : postings) {
            const std::int64_t offset = static_cast<std::int64_t>(p.frame()) - at + kOffsetBias;
            votes.push_back((static_cast<std::uint64_t>(p.track()) << 32U) |
                            static_cast<std::uint64_t>(offset));
        }
    }
    std::ranges::sort(votes);

    std::vector<Match> best;
    const double tracks = static_cast<double>(index_->tracks().size());
    for (std::size_t start = 0; start < votes.size();) {
        const auto track = static_cast<std::uint32_t>(votes[start] >> 32U);
        std::size_t end = start;
        std::size_t low = start;
        std::size_t top_low = start;
        std::size_t top_count = 0;
        // Sliding window over sorted offsets: the densest run of width kOffsetWindow + 1.
        for (; end < votes.size() && votes[end] >> 32U == track; ++end) {
            while (votes[end] - votes[low] > static_cast<std::uint64_t>(kOffsetWindow)) ++low;
            if (end - low + 1 > top_count) {
                top_count = end - low + 1;
                top_low = low;
            }
        }
        if (top_count >= 3) {
            double sum = 0.0;
            for (std::size_t i = top_low; i < top_low + top_count; ++i) {
                sum += static_cast<double>(static_cast<std::int64_t>(votes[i] & 0xFFFFFFFFU) -
                                           kOffsetBias);
            }
            const double places = static_cast<double>(index_->tracks()[track].frames + span) + 1.0;
            const double chance =
                static_cast<double>(end - start) * static_cast<double>(kOffsetWindow + 1) / places;
            const auto count = static_cast<std::uint32_t>(top_count);
            const double log_alarms =
                log10_poisson_tail(count, chance) + std::log10(places * tracks);
            best.push_back({track, sum / static_cast<double>(top_count), speed, count,
                            std::max(0.0, -log_alarms)});
        }
        start = end;
    }
    const auto order = [](const Match& a, const Match& b) {
        if (a.score != b.score) return a.score > b.score;
        return a.votes != b.votes ? a.votes > b.votes : a.track < b.track;
    };
    const auto keep = static_cast<std::ptrdiff_t>(std::min(limit, best.size()));
    std::partial_sort(best.begin(), best.begin() + keep, best.end(), order);
    best.erase(best.begin() + keep, best.end());
    return best;
}

std::vector<Match> Matcher::match(std::span<const Landmark> query, std::size_t limit,
                                  std::uint32_t origin, double speed_hint) const {
    const auto attempt = [&](double speed) {
        auto found = candidates(query, speed, limit);
        std::erase_if(found, [this](const Match& m) { return !accepted(m); });
        for (Match& m : found) {
            const double lead =
                static_cast<double>(query.front().frame) - static_cast<double>(origin);
            m.position -= lead * speed;
        }
        return found;
    };
    const bool has_hint = speed_hint != 1.0;
    if (has_hint) {
        if (auto found = attempt(speed_hint); !found.empty()) return found;
    }
    for (std::size_t i = 0; i < config_.speeds.size(); ++i) {
        if (has_hint && config_.speeds[i] == speed_hint) continue;
        auto found = attempt(config_.speeds[i]);
        if (found.empty()) continue;
        // A neighbouring speed can also pass, with fewer votes. Walk outwards while it improves:
        // the grid alternates sides, so the next step on the same side is two places on.
        for (std::size_t side = i == 0 ? 1 : i + 2; side <= i + 2; ++side) {
            for (std::size_t next = side; next < config_.speeds.size(); next += 2) {
                auto better = attempt(config_.speeds[next]);
                if (better.empty() || better.front().votes <= found.front().votes) break;
                found = std::move(better);
            }
        }
        return found;
    }
    return {};
}

std::vector<Match> Matcher::identify(std::span<const float> audio, std::size_t limit) const {
    const auto marks = pair_peaks(find_peaks(audio));
    return match(marks, limit);
}

std::vector<std::uint32_t> Matcher::supporting_frames(std::span<const Landmark> query,
                                                      const Match& match,
                                                      std::uint32_t origin) const {
    std::vector<std::uint32_t> frames;
    for (const Landmark& mark : query) {
        const std::uint32_t hash = landmark_hash(mark, match.speed);
        if (hash == kNoHash) continue;
        const double lead = static_cast<double>(mark.frame) - static_cast<double>(origin);
        const double expected = match.position + lead * match.speed;
        for (const Posting p : index_->find(hash)) {
            if (p.track() == match.track &&
                std::abs(static_cast<double>(p.frame()) - expected) <= 2.0) {
                frames.push_back(mark.frame);
                break;
            }
        }
    }
    return frames;
}

}  // namespace bmm
