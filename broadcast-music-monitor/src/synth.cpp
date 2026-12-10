#include "bmm/synth.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdio>
#include <span>

#include "bmm/rng.hpp"

namespace bmm {
namespace {

constexpr std::size_t kSteps = 16;  ///< sixteenth notes per bar
constexpr std::size_t kSectionBars = 4;
constexpr int kRest = -100;

struct Section {
    std::array<int, kSectionBars> chords{};  ///< scale degree of each bar's chord
    std::array<int, kSectionBars * kSteps> tune{};
    std::array<bool, kSteps> bass{};
};

struct Composition {
    int root = 48;
    std::array<int, 7> scale{};
    std::array<Section, 3> sections;  ///< verse, chorus, bridge
    std::array<bool, kSteps> kick{};
    std::array<bool, kSteps> snare{};
    std::array<bool, kSteps> hat{};
};

struct Performance {
    double step_seconds = 0.125;
    double detune = 1.0;
    double swing = 0;
    double looseness = 0.006;  ///< seconds of timing error per note
    std::array<double, 6> lead{};
    std::array<double, 6> pad{};
    double lead_decay = 3;
    double lead_level = 0.2;
    double pad_level = 0.06;
    double bass_level = 0.2;
    double drum_level = 0.25;
};

Composition compose(std::uint64_t seed) {
    Rng rng(seed);
    Composition c;
    c.root = 43 + static_cast<int>(rng.index(12));
    c.scale =
        rng.chance(0.55) ? std::array{0, 2, 4, 5, 7, 9, 11} : std::array{0, 2, 3, 5, 7, 8, 10};
    constexpr std::array kChordChoices = {0, 3, 4, 5, 1, 2};
    for (Section& s : c.sections) {
        for (int& chord : s.chords) chord = kChordChoices[rng.index(kChordChoices.size())];
        s.chords[0] = rng.chance(0.6) ? 0 : s.chords[0];
        const double density = rng.uniform(0.28, 0.6);
        int degree = 7 + static_cast<int>(rng.index(5));
        for (std::size_t i = 0; i < s.tune.size(); ++i) {
            const bool strong = i % 4 == 0;
            if (!rng.chance(strong ? density + 0.25 : density * 0.6)) {
                s.tune[i] = kRest;
                continue;
            }
            degree = std::clamp(degree + static_cast<int>(rng.index(5)) - 2, 4, 16);
            s.tune[i] = degree;
        }
        for (std::size_t i = 0; i < kSteps; ++i) s.bass[i] = i == 0 || rng.chance(0.3);
    }
    for (std::size_t i = 0; i < kSteps; ++i) {
        c.kick[i] = i == 0 || i == 8 || rng.chance(0.12);
        c.snare[i] = i == 4 || i == 12 || rng.chance(0.04);
        c.hat[i] = i % 2 == 0 || rng.chance(0.25);
    }
    return c;
}

Performance perform(Rng& rng) {
    Performance p;
    p.step_seconds = 60.0 / rng.uniform(78, 148) / 4.0;
    p.detune = std::pow(2.0, rng.uniform(-12, 12) / 1200.0);
    p.swing = rng.chance(0.3) ? rng.uniform(0.05, 0.2) : 0.0;
    p.looseness = rng.uniform(0.002, 0.012);
    const double lead_tilt = rng.uniform(0.5, 1.6);
    const double pad_tilt = rng.uniform(0.8, 2.0);
    for (std::size_t h = 0; h < p.lead.size(); ++h) {
        const double n = static_cast<double>(h + 1);
        p.lead[h] = std::pow(n, -lead_tilt) * rng.uniform(0.4, 1.0);
        p.pad[h] = std::pow(n, -pad_tilt) * rng.uniform(0.4, 1.0);
    }
    p.lead_decay = rng.uniform(1.5, 7.0);
    p.lead_level = rng.uniform(0.14, 0.26);
    p.pad_level = rng.uniform(0.03, 0.08);
    p.bass_level = rng.uniform(0.12, 0.25);
    p.drum_level = rng.uniform(0.08, 0.3);
    return p;
}

/// Adds decaying harmonics. Each one is a rotating complex number, which avoids a sin() per sample.
void add_note(std::span<float> out, double start, double seconds, double hz, double level,
              std::span<const double> harmonics, double decay) {
    if (start < 0) start = 0;
    const std::size_t from = seconds_to_samples(start);
    const std::size_t to = std::min(out.size(), from + seconds_to_samples(seconds));
    constexpr double kAttack = 0.008 * kSampleRate;
    constexpr double kRelease = 0.02 * kSampleRate;
    for (std::size_t h = 0; h < harmonics.size(); ++h) {
        const double f = hz * static_cast<double>(h + 1);
        if (f > 3800.0) break;
        const double turn = 2.0 * kPi * f / kSampleRate;
        const double shrink = std::exp(-decay * (1.0 + 0.4 * static_cast<double>(h)) / kSampleRate);
        const double re = std::cos(turn) * shrink;
        const double im = std::sin(turn) * shrink;
        double x = 0.0;
        double y = level * harmonics[h];
        for (std::size_t i = from; i < to; ++i) {
            const double since = static_cast<double>(i - from);
            const double until = static_cast<double>(to - i);
            const double envelope = std::min({1.0, since / kAttack, until / kRelease});
            out[i] += static_cast<float>(x * envelope);
            const double next_x = x * re + y * im;
            y = y * re - x * im;
            x = next_x;
        }
    }
}

void add_kick(std::span<float> out, double start, double level) {
    const std::size_t from = seconds_to_samples(std::max(0.0, start));
    const std::size_t to = std::min(out.size(), from + seconds_to_samples(0.16));
    double phase = 0.0;
    for (std::size_t i = from; i < to; ++i) {
        const double t = static_cast<double>(i - from) / kSampleRate;
        phase += 2.0 * kPi * (48.0 + 110.0 * std::exp(-t * 35.0)) / kSampleRate;
        out[i] += static_cast<float>(level * std::exp(-t * 16.0) * std::sin(phase));
    }
}

void add_noise_hit(std::span<float> out, double start, double seconds, double level, double decay,
                   bool bright, Rng& rng) {
    const std::size_t from = seconds_to_samples(std::max(0.0, start));
    const std::size_t to = std::min(out.size(), from + seconds_to_samples(seconds));
    double previous = 0.0;
    for (std::size_t i = from; i < to; ++i) {
        const double t = static_cast<double>(i - from) / kSampleRate;
        const double white = rng.uniform(-1.0, 1.0);
        const double sample = bright ? white - previous : 0.6 * white + 0.4 * previous;
        previous = white;
        out[i] += static_cast<float>(level * std::exp(-t * decay) * sample);
    }
}

double pitch(const Composition& c, int degree, int octave) {
    const int wrapped = degree % 7;
    const int midi =
        c.root + c.scale[static_cast<std::size_t>(wrapped)] + 12 * (degree / 7 + octave);
    return 440.0 * std::pow(2.0, (midi - 69) / 12.0);
}

constexpr std::array kFirst = {"Paper",  "Silver", "Midnight", "Northern", "Borrowed", "Hollow",
                               "Amber",  "Slow",   "Electric", "Winter",   "Quiet",    "Second",
                               "Broken", "Golden", "Distant",  "Little"};
constexpr std::array kSecond = {"Harbour", "Lanterns", "Motorway", "Weather", "Telephones",
                                "Rivers",  "Saturday", "Orchard",  "Signals", "Staircase",
                                "Shadows", "Platform", "Letters",  "Horizon", "Arcade"};
constexpr std::array kBandA = {"The Calder", "Marrow", "Ivy", "Tin", "Saint Osric", "Pale",
                               "Juniper",    "Fenn",   "Low", "Ada", "Hessle",      "Copper"};
constexpr std::array kBandB = {"Street", "Parade", "Lowe",    "Foxes", "Assembly", "Machine",
                               "Hart",   "Choir",  "Sisters", "Union", "Quarter"};

template <std::size_t N>
std::string pick(const std::array<const char*, N>& words, Rng& rng) {
    return words[rng.index(N)];
}

}  // namespace

std::vector<TrackSpec> make_catalogue(std::uint64_t seed, std::size_t tracks, double min_seconds,
                                      double max_seconds, double rerecordings) {
    Rng rng(seed ^ 0xCA7A10609E5EEDULL);
    std::vector<TrackSpec> list;
    list.reserve(tracks);
    for (std::size_t i = 0; i < tracks; ++i) {
        TrackSpec t;
        std::array<char, 16> isrc{};
        std::snprintf(isrc.data(), isrc.size(), "GBZ%02u26%05u", static_cast<unsigned>(seed % 100U),
                      static_cast<unsigned>(i % 100000U));
        t.info.isrc = isrc.data();
        t.info.artist = pick(kBandA, rng) + " " + pick(kBandB, rng);
        t.info.title = pick(kFirst, rng) + " " + pick(kSecond, rng);
        t.composition = rng.next();
        t.performance = rng.next();
        t.seconds = rng.uniform(min_seconds, max_seconds);
        if (i > 0 && rng.chance(rerecordings)) {
            const TrackSpec& original = list[rng.index(i)];
            t.composition = original.composition;
            t.info.title = original.info.title;
            if (t.info.title.find('(') == std::string::npos) {
                t.info.title += rng.chance(0.5) ? " (Live)" : " (Re-recorded)";
            }
        }
        list.push_back(std::move(t));
    }
    return list;
}

Samples render_track(const TrackSpec& spec) {
    const Composition song = compose(spec.composition);
    Rng rng(spec.performance);
    const Performance p = perform(rng);
    Samples out(seconds_to_samples(spec.seconds), 0.0F);
    constexpr std::array<std::size_t, 10> kForm = {0, 0, 1, 0, 1, 2, 0, 1, 2, 1};
    constexpr std::array<double, 3> kBass = {1.0, 0.45, 0.2};
    const double bar_seconds = p.step_seconds * kSteps;
    const auto bars = static_cast<std::size_t>(spec.seconds / bar_seconds) + 1;

    for (std::size_t bar = 0; bar < bars; ++bar) {
        const Section& s = song.sections[kForm[bar / kSectionBars % kForm.size()]];
        const std::size_t in_section = bar % kSectionBars;
        const double bar_start = static_cast<double>(bar) * bar_seconds;
        const int chord = s.chords[in_section];
        for (const int third : {0, 2, 4}) {
            add_note(out, bar_start + p.looseness * rng.normal(), bar_seconds * 0.98,
                     pitch(song, chord + third, 1) * p.detune, p.pad_level, p.pad, 0.5);
        }
        for (std::size_t step = 0; step < kSteps; ++step) {
            const double late = step % 2 == 1 ? p.swing * p.step_seconds : 0.0;
            const double at = bar_start + static_cast<double>(step) * p.step_seconds + late +
                              p.looseness * rng.normal();
            const double touch = rng.uniform(0.75, 1.1);
            int note = s.tune[in_section * kSteps + step];
            // Players vary a phrase when it comes round again.
            if (bar >= 2 * kSectionBars && rng.chance(0.12)) {
                note = note == kRest ? 7 + chord : std::min(16, note + 2);
            }
            if (note != kRest) {
                const double length = p.step_seconds * rng.uniform(1.5, 4.0);
                add_note(out, at, length, pitch(song, note, 1) * p.detune, p.lead_level * touch,
                         p.lead, p.lead_decay);
            }
            if (s.bass[step]) {
                add_note(out, at, p.step_seconds * 2.5, pitch(song, chord, 0) * p.detune,
                         p.bass_level * touch, kBass, 3.0);
            }
            if (song.kick[step]) add_kick(out, at, p.drum_level * 1.4 * touch);
            if (song.snare[step]) {
                add_noise_hit(out, at, 0.18, p.drum_level * 0.7 * touch, 22.0, false, rng);
            }
            if (song.hat[step]) {
                add_noise_hit(out, at, 0.05, p.drum_level * 0.22 * touch, 70.0, true, rng);
            }
        }
    }
    float loudest = 1e-6F;
    for (const float v : out) loudest = std::max(loudest, std::abs(v));
    for (float& v : out) v *= 0.8F / loudest;
    return out;
}

Samples render_speech(std::uint64_t seed, double seconds) {
    Rng rng(seed ^ 0x5BEEC4ULL);
    Samples out(seconds_to_samples(seconds), 0.0F);
    constexpr std::array<std::array<double, 3>, 6> kVowels = {{{730, 1090, 2440},
                                                               {270, 2290, 3010},
                                                               {300, 870, 2240},
                                                               {530, 1840, 2480},
                                                               {570, 840, 2410},
                                                               {660, 1720, 2410}}};
    const double voice = rng.uniform(95, 210);
    double phase = 0.0;
    std::array<double, 3> y1{};
    std::array<double, 3> y2{};
    std::size_t at = 0;
    while (at < out.size()) {
        const bool pause = rng.chance(0.14);
        const bool fricative = !pause && rng.chance(0.2);
        const std::size_t length = seconds_to_samples(rng.uniform(0.09, pause ? 0.45 : 0.24));
        const std::size_t end = std::min(out.size(), at + length);
        const auto& vowel = kVowels[rng.index(kVowels.size())];
        const double f0 = voice * rng.uniform(0.85, 1.2);
        const double glide = rng.uniform(-0.15, 0.1);
        for (std::size_t start = at; at < end; ++at) {
            const double x = static_cast<double>(at - start) / static_cast<double>(length);
            phase += f0 * (1.0 + glide * x) / kSampleRate;
            double source = 0.0;
            if (phase >= 1.0) {
                phase -= 1.0;
                source = fricative ? 0.0 : 1.0;
            }
            source += (fricative ? 0.35 : 0.01) * rng.uniform(-1.0, 1.0);
            if (pause) source = 0.0;
            double sum = 0.0;
            for (std::size_t k = 0; k < 3; ++k) {
                const double radius =
                    std::exp(-kPi * (70.0 + 40.0 * static_cast<double>(k)) / kSampleRate);
                const double c = 2.0 * radius * std::cos(2.0 * kPi * vowel[k] / kSampleRate);
                const double y = source + c * y1[k] - radius * radius * y2[k];
                y2[k] = y1[k];
                y1[k] = y;
                sum += y / (1.0 + static_cast<double>(k));
            }
            out[at] = static_cast<float>(sum * std::sin(kPi * std::min(1.0, x + 0.05)) * 0.12);
        }
    }
    return out;
}

}  // namespace bmm
