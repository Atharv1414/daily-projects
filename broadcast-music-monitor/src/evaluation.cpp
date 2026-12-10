#include "bmm/evaluation.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <functional>
#include <limits>
#include <mutex>

#include "bmm/dsp.hpp"
#include "bmm/rng.hpp"

namespace bmm {
namespace {

constexpr double kSpeedLimit = 0.04;

template <typename F>
double timed_ms(F&& work) {
    const auto start = std::chrono::steady_clock::now();
    work();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start)
        .count();
}

std::uint64_t clip_seed(std::uint64_t seed, std::size_t i) {
    return seed * 1000003ULL + static_cast<std::uint64_t>(i) * 7919ULL;
}

MatchConfig matching(double min_score, bool speeds) {
    MatchConfig config;
    config.min_score = min_score;
    if (speeds) config.speeds = speed_grid(kSpeedLimit);
    return config;
}

struct Clip {
    std::size_t track = 0;
    double start = 0;
    Samples audio;
};

Clip cut(const std::vector<TrackSpec>& source, const Condition& condition, std::uint64_t seed) {
    Rng rng(seed);
    Clip clip;
    clip.track = rng.index(source.size());
    const double needed = condition.seconds * condition.speed + 0.5;
    clip.start = rng.uniform(0.0, std::max(0.1, source[clip.track].seconds - needed));
    clip.audio = degraded_clip(render_track(source[clip.track]), clip.start, condition, rng.next());
    return clip;
}

}  // namespace

std::vector<Condition> standard_conditions() {
    const auto make = [](std::string name, const std::function<void(Condition&)>& change) {
        Condition c;
        c.name = std::move(name);
        change(c);
        return c;
    };
    return {
        make("clean, 10 s", [](Condition&) {}),
        make("clean, 3 s", [](Condition& c) { c.seconds = 3; }),
        make("station processing, 10 s", [](Condition& c) { c.processed = true; }),
        make("white noise 10 dB, 10 s", [](Condition& c) { c.white_noise_db = 10; }),
        make("white noise 0 dB, 10 s", [](Condition& c) { c.white_noise_db = 0; }),
        make("white noise -5 dB, 10 s", [](Condition& c) { c.white_noise_db = -5; }),
        make("voice as loud as music, 10 s", [](Condition& c) { c.speech_db = 0; }),
        make("voice 6 dB louder, 10 s", [](Condition& c) { c.speech_db = -6; }),
        make("phone near a speaker, 10 s",
             [](Condition& c) {
                 c.processed = true;
                 c.telephone = true;
                 c.white_noise_db = 5;
             }),
        make("played 1% fast, 10 s", [](Condition& c) { c.speed = 1.01; }),
        make("played 2.3% fast, 10 s", [](Condition& c) { c.speed = 1.023; }),
        make("2.3% fast + processing + 5 dB",
             [](Condition& c) {
                 c.speed = 1.023;
                 c.processed = true;
                 c.white_noise_db = 5;
             }),
    };
}

Samples degraded_clip(const Samples& track, double start_seconds, const Condition& condition,
                      std::uint64_t seed) {
    Rng rng(seed);
    const std::size_t from = std::min(track.size(), seconds_to_samples(start_seconds));
    const std::size_t length =
        std::min(track.size() - from, seconds_to_samples(condition.seconds * condition.speed));
    Samples clip = resample(std::span(track).subspan(from, length), condition.speed);
    if (condition.speech_db < 999) {
        mix_at_snr(clip, render_speech(rng.next(), condition.seconds), condition.speech_db);
    }
    if (condition.processed) broadcast_chain(clip);
    if (condition.telephone) telephone_band(clip);
    if (condition.white_noise_db < 999) add_white_noise(clip, condition.white_noise_db, rng);
    return clip;
}

Evaluation::Evaluation(const std::vector<TrackSpec>& catalogue,
                       const std::vector<TrackSpec>& outsiders, const FingerprintIndex& index,
                       unsigned threads)
    : catalogue_(&catalogue), outsiders_(&outsiders), index_(&index), threads_(threads) {
    for (const TrackSpec& spec : catalogue) baseline_.add(render_track(spec));
}

Thresholds Evaluation::calibrate(std::uint64_t seed, std::size_t clips) const {
    Thresholds limits;
    limits.baseline_correlation = -1;
    std::mutex guard;
    const Matcher matcher(*index_);
    const auto grid = speed_grid(kSpeedLimit);
    const auto conditions = standard_conditions();
    parallel_for(clips, threads_, [&](std::size_t i) {
        const Clip clip = cut(*outsiders_, conditions[i % conditions.size()], clip_seed(seed, i));
        const auto marks = pair_peaks(find_peaks(clip.audio));
        double normal = 0.0;
        double any_speed = 0.0;
        for (const double speed : grid) {
            const auto top = matcher.candidates(marks, speed, 1);
            const double score = top.empty() ? 0.0 : top.front().score;
            if (speed == 1.0) normal = score;
            any_speed = std::max(any_speed, score);
        }
        const double correlation = baseline_.best(clip.audio).correlation;
        const std::scoped_lock lock(guard);
        limits.landmark_score = std::max(limits.landmark_score, normal);
        limits.landmark_score_speeds = std::max(limits.landmark_score_speeds, any_speed);
        limits.baseline_correlation = std::max(limits.baseline_correlation, correlation);
    });
    return limits;
}

namespace {

void mark(Outcome& outcome, bool answered, bool right, double ms) {
    ++outcome.clips;
    if (answered && right) ++outcome.correct;
    if (answered && !right) ++outcome.wrong;
    outcome.milliseconds += ms;
}

}  // namespace

EvaluationRow Evaluation::run(const Condition& condition, std::uint64_t seed, std::size_t clips,
                              const Thresholds& limits) const {
    EvaluationRow row;
    row.condition = condition;
    const Matcher normal(*index_, matching(limits.landmark_score, false));
    const Matcher speeds(*index_, matching(limits.landmark_score_speeds, true));
    std::mutex guard;
    parallel_for(clips, threads_, [&](std::size_t i) {
        const Clip clip = cut(*catalogue_, condition, clip_seed(seed, i));
        std::vector<Match> a;
        std::vector<Match> b;
        BandBaseline::Hit c;
        const double a_ms = timed_ms([&] { a = normal.identify(clip.audio); });
        const double b_ms = timed_ms([&] { b = speeds.identify(clip.audio); });
        const double c_ms = timed_ms([&] { c = baseline_.best(clip.audio); });
        const auto right = [&](const std::vector<Match>& m) {
            return !m.empty() && m[0].track == clip.track;
        };
        const std::scoped_lock lock(guard);
        mark(row.landmarks, !a.empty(), right(a), a_ms);
        mark(row.landmarks_speeds, !b.empty(), right(b), b_ms);
        mark(row.baseline, c.correlation > limits.baseline_correlation, c.track == clip.track,
             c_ms);
    });
    for (Outcome* o : {&row.landmarks, &row.landmarks_speeds, &row.baseline}) {
        o->milliseconds /= static_cast<double>(std::max<std::size_t>(1, o->clips));
    }
    return row;
}

EvaluationRow Evaluation::run_outsiders(std::uint64_t seed, std::size_t clips,
                                        const Thresholds& limits) const {
    EvaluationRow row;
    row.condition.name = "recordings not in the catalogue";
    const Matcher normal(*index_, matching(limits.landmark_score, false));
    const Matcher speeds(*index_, matching(limits.landmark_score_speeds, true));
    const auto conditions = standard_conditions();
    std::mutex guard;
    parallel_for(clips, threads_, [&](std::size_t i) {
        const Clip clip = cut(*outsiders_, conditions[i % conditions.size()], clip_seed(seed, i));
        const bool a = !normal.identify(clip.audio).empty();
        const bool b = !speeds.identify(clip.audio).empty();
        const bool c = baseline_.best(clip.audio).correlation > limits.baseline_correlation;
        const std::scoped_lock lock(guard);
        mark(row.landmarks, a, false, 0);
        mark(row.landmarks_speeds, b, false, 0);
        mark(row.baseline, c, false, 0);
    });
    return row;
}

}  // namespace bmm
