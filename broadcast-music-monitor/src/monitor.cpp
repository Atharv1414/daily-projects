#include "bmm/monitor.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>

namespace bmm {
namespace {

constexpr std::uint32_t kPairReach = 64;  ///< frames after an anchor that can hold its partner

/// The first frame that begins a dense run. A lone coincidence before the song starts would
/// otherwise move the start time by seconds.
template <typename Iterator>
std::uint32_t first_dense(Iterator begin, Iterator end) {
    constexpr std::ptrdiff_t kNeeded = 4;
    constexpr std::int64_t kWithin = 32;
    for (auto it = begin; end - it >= kNeeded; ++it) {
        const auto ahead = static_cast<std::int64_t>(*(it + (kNeeded - 1)));
        if (std::abs(ahead - static_cast<std::int64_t>(*it)) <= kWithin) return *it;
    }
    return *begin;
}

double median(std::vector<double> values) {
    if (values.empty()) return 0.0;
    const auto middle = values.begin() + static_cast<std::ptrdiff_t>(values.size() / 2);
    std::ranges::nth_element(values, middle);
    return *middle;
}

double overlap(double a0, double a1, double b0, double b1) {
    return std::max(0.0, std::min(a1, b1) - std::max(a0, b0));
}

}  // namespace

StationMonitor::StationMonitor(const Matcher& matcher, MonitorConfig config)
    : matcher_(&matcher), config_(config) {}

void StationMonitor::push(std::span<const float> audio) {
    // Large pushes are split so that the peak buffer stays small.
    constexpr std::size_t kChunk = kSampleRate * 4;
    std::vector<Peak> fresh;
    for (std::size_t at = 0; at < audio.size(); at += kChunk) {
        fresh.clear();
        stream_.push(audio.subspan(at, std::min(kChunk, audio.size() - at)), fresh);
        peaks_.insert(peaks_.end(), fresh.begin(), fresh.end());
        evaluate_ready(false);
    }
}

void StationMonitor::evaluate_ready(bool flushing) {
    while (flushing ? next_window_ < stream_.frames_seen()
                    : next_window_ + config_.window + kPairReach <= stream_.frames_final()) {
        evaluate(next_window_);
        next_window_ += config_.hop;
        while (!peaks_.empty() && peaks_.front().frame < next_window_) peaks_.pop_front();
    }
}

void StationMonitor::evaluate(std::uint32_t start) {
    const std::uint32_t end = start + config_.window;
    std::vector<Peak> local;
    for (const Peak& p : peaks_) {
        if (p.frame >= end + kPairReach) break;
        local.push_back(p);
    }
    auto marks = pair_peaks(local);
    std::erase_if(marks, [end](const Landmark& m) { return m.frame >= end; });

    if (!marks.empty()) {
        ++queries_;
        const auto found = matcher_->match(marks, config_.tracks_per_window, start, speed_hint_);
        for (const Match& m : found) {
            auto same = std::ranges::find_if(open_, [&](const OpenPlay& o) {
                const double moved =
                    static_cast<double>(start - o.latest_window) * 0.5 * (m.speed + o.latest.speed);
                return o.latest.track == m.track &&
                       std::abs(o.latest.position + moved - m.position) <= config_.drift;
            });
            if (same == open_.end()) {
                open_.push_back({m, start, 0, 0.0, start, m.position, {}});
                same = open_.end() - 1;
            }
            same->latest = m;
            same->latest_window = start;
            same->votes += m.votes;
            same->score = std::max(same->score, m.score);
            for (const std::uint32_t f : matcher_->supporting_frames(marks, m, start)) {
                if (same->support.empty() || f > same->support.back()) same->support.push_back(f);
            }
        }
        if (!found.empty()) speed_hint_ = found.front().speed;
    }
    std::erase_if(open_, [&](const OpenPlay& o) {
        const bool stale = start - o.latest_window > config_.max_silence;
        if (stale) close(o);
        return stale;
    });
}

void StationMonitor::close(const OpenPlay& open) {
    if (open.support.empty()) return;
    Play play;
    play.track = open.latest.track;
    const std::uint32_t first = first_dense(open.support.begin(), open.support.end());
    const std::uint32_t last = first_dense(open.support.rbegin(), open.support.rend());
    play.start = frames_to_seconds(first);
    // Landmarks near the end have no partner left to pair with, so the last anchor is early by
    // about the typical gap. The window length itself is added back.
    play.end = frames_to_seconds(last) + static_cast<double>(kFrameSize) / kSampleRate;
    play.speed = open.latest.speed;
    const double lead = static_cast<double>(first) - static_cast<double>(open.first_window);
    play.track_position = frames_to_seconds(open.first_position + lead * play.speed);
    play.score = open.score;
    play.votes = open.votes;
    if (play.seconds() >= config_.min_seconds) closed_.push_back(play);
}

std::vector<Play> StationMonitor::finish() {
    std::vector<Peak> rest;
    stream_.finish(rest);
    peaks_.insert(peaks_.end(), rest.begin(), rest.end());
    evaluate_ready(true);
    for (const OpenPlay& o : open_) close(o);
    open_.clear();
    return resolve_overlaps(std::exchange(closed_, {}));
}

std::vector<Play> resolve_overlaps(std::vector<Play> plays) {
    std::ranges::sort(plays, [](const Play& a, const Play& b) {
        return a.votes != b.votes ? a.votes > b.votes : a.start < b.start;
    });
    std::vector<Play> kept;
    for (const Play& p : plays) {
        const bool explained = std::ranges::any_of(kept, [&p](const Play& k) {
            return overlap(p.start, p.end, k.start, k.end) > 0.5 * p.seconds();
        });
        if (!explained) kept.push_back(p);
    }
    std::ranges::sort(kept, {}, &Play::start);
    return kept;
}

double LogQuality::recall() const {
    return true_plays == 0 ? 1.0 : static_cast<double>(correct) / static_cast<double>(true_plays);
}
double LogQuality::precision() const {
    return logged == 0 ? 1.0 : static_cast<double>(correct) / static_cast<double>(logged);
}

LogQuality compare_with_truth(std::span<const Play> log, std::span<const TruePlay> truth) {
    LogQuality q;
    q.logged = log.size();
    std::vector<bool> used(log.size(), false);
    std::vector<double> start_errors;
    std::vector<double> end_errors;
    for (const TruePlay& t : truth) {
        if (!t.track || t.end - t.start < 5.0) continue;
        ++q.true_plays;
        for (std::size_t i = 0; i < log.size(); ++i) {
            const Play& p = log[i];
            if (used[i] || p.track != *t.track ||
                overlap(p.start, p.end, t.start, t.end) < 0.5 * (t.end - t.start)) {
                continue;
            }
            used[i] = true;
            ++q.correct;
            start_errors.push_back(std::abs(p.start - t.start));
            end_errors.push_back(std::abs(p.end - t.end));
            break;
        }
    }
    q.median_start_error = median(std::move(start_errors));
    q.median_end_error = median(std::move(end_errors));
    return q;
}

std::string play_log_csv(const std::string& station, std::span<const Play> plays,
                         const std::vector<TrackInfo>& tracks) {
    std::string csv = "station,start,end,seconds,isrc,title,artist,track_position,speed,score\n";
    for (const Play& p : plays) {
        const TrackInfo& t = tracks.at(p.track);
        std::array<char, 96> numbers{};
        std::snprintf(numbers.data(), numbers.size(), "%.1f,%.3f,%.1f", p.track_position, p.speed,
                      p.score);
        csv += csv_field(station) + "," + clock_time(p.start) + "," + clock_time(p.end) + "," +
               std::to_string(std::lround(p.seconds())) + "," + t.isrc + "," + csv_field(t.title) +
               "," + csv_field(t.artist) + "," + numbers.data() + "\n";
    }
    return csv;
}

}  // namespace bmm
