#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>

#include "bmm/broadcast.hpp"
#include "bmm/evaluation.hpp"
#include "bmm/index.hpp"
#include "bmm/matcher.hpp"
#include "bmm/monitor.hpp"
#include "bmm/royalty.hpp"
#include "bmm/synth.hpp"
#include "bmm/wav.hpp"

namespace {

using namespace bmm;
namespace fs = std::filesystem;

constexpr std::string_view kUsage = R"(bmm: find out which recordings a radio station played

  bmm demo      [--tracks 300] [--hours 1] [--fee 2500] [--csv log.csv]
                three synthetic stations, monitored and paid, marked against the truth
  bmm generate  --out DIR [--tracks 20] [--minutes 10]
                write a small catalogue and a broadcast as WAV files
  bmm index     --catalogue DIR/catalogue.csv --out FILE
  bmm identify  --index FILE --clip FILE.wav [--speeds]
  bmm monitor   --index FILE --recording FILE.wav [--station NAME] [--speeds] [--csv FILE]
  bmm eval      [--tracks 300] [--clips 200]
                accuracy on damaged clips against a band-correlation baseline
  bmm plot      --out FILE.svg
                the peaks of ten seconds of music, before and after the damage of a broadcast

  Common: --seed N (default 7), --threads N (default: all cores), --min-score X
)";

struct UsageError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

class Options {
  public:
    Options(int argc, char** argv) {
        for (int i = 2; i < argc; ++i) {
            const std::string name = argv[i];
            if (!name.starts_with("--")) throw UsageError("unexpected argument: " + name);
            if (name == "--speeds") {
                values_[name] = "1";
            } else if (++i < argc) {
                values_[name] = argv[i];
            } else {
                throw UsageError(name + " needs a value");
            }
        }
    }
    std::optional<std::string> text(const std::string& name) {
        const auto node = values_.extract(name);
        return node.empty() ? std::nullopt : std::optional(node.mapped());
    }
    std::string required(const std::string& name) {
        auto value = text(name);
        if (!value) throw UsageError(name + " is required");
        return *value;
    }
    double number(const std::string& name, double fallback, double low, double high) {
        const auto value = text(name);
        if (!value) return fallback;
        std::istringstream in(*value);
        double v = 0;
        if (!(in >> v) || !in.eof() || v < low || v > high) {
            throw UsageError(name + " must be a number from " + std::to_string(low) + " to " +
                             std::to_string(high));
        }
        return v;
    }
    std::size_t count(const std::string& name, std::size_t fallback, std::size_t high) {
        return static_cast<std::size_t>(
            number(name, static_cast<double>(fallback), 1, static_cast<double>(high)));
    }
    void done() const {
        if (!values_.empty()) throw UsageError("unknown option " + values_.begin()->first);
    }

  private:
    std::map<std::string, std::string> values_;
};

template <typename T>
T unwrap(Result<T> result) {
    if (!result) throw std::runtime_error(result.error());
    return std::move(result).value();
}

double seconds_since(std::chrono::steady_clock::time_point start) {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
}

void write_text(const fs::path& path, const std::string& text) {
    std::ofstream file(path);
    file << text;
    file.flush();
    if (!file) throw std::runtime_error("cannot write " + path.string());
}

std::vector<TrackInfo> infos(const std::vector<TrackSpec>& specs) {
    std::vector<TrackInfo> list;
    for (const auto& s : specs) list.push_back(s.info);
    return list;
}

FingerprintIndex index_catalogue(const std::vector<TrackSpec>& specs, unsigned threads) {
    return unwrap(FingerprintIndex::build(
        infos(specs), [&specs](std::size_t i) { return render_track(specs[i]); }, threads));
}

void print_log(const std::vector<Play>& plays, const std::vector<TrackInfo>& tracks,
               std::size_t limit) {
    std::printf("  %-8s  %-8s  %5s  %-12s  %-30s %-20s %6s\n", "start", "end", "secs", "ISRC",
                "title", "artist", "speed");
    for (std::size_t i = 0; i < std::min(limit, plays.size()); ++i) {
        const Play& p = plays[i];
        const TrackInfo& t = tracks[p.track];
        std::printf("  %-8s  %-8s  %5.0f  %-12s  %-30s %-20s %6.3f\n", clock_time(p.start).c_str(),
                    clock_time(p.end).c_str(), p.seconds(), t.isrc.c_str(), t.title.c_str(),
                    t.artist.c_str(), p.speed);
    }
    if (plays.size() > limit) std::printf("  ... %zu more\n", plays.size() - limit);
}

int demo(Options& options, std::uint64_t seed, unsigned threads, MatchConfig match) {
    const std::size_t tracks = options.count("--tracks", 300, 20000);
    const double hours = options.number("--hours", 1, 0.05, 24);
    const auto fee = static_cast<std::int64_t>(options.number("--fee", 2500, 1, 1e7) * 100);
    const auto csv = options.text("--csv");
    options.done();

    const auto catalogue = make_catalogue(seed, tracks);
    const auto unknown = make_catalogue(seed + 50, 40, 100, 200, 0);
    auto start = std::chrono::steady_clock::now();
    const FingerprintIndex index = index_catalogue(catalogue, threads);
    double audio_hours = 0;
    for (const auto& t : catalogue) audio_hours += t.seconds / 3600;
    std::printf("catalogue   %zu recordings, %.1f hours, %zu landmarks, %.1f MB index (%.1f s)\n\n",
                tracks, audio_hours, index.postings(),
                static_cast<double>(index.memory_bytes()) / 1e6, seconds_since(start));

    struct Station {
        std::string name;
        double speed;
        double noise_db;
    };
    const std::array<Station, 3> stations = {{{"Severn Sound FM", 1.0, 25},
                                              {"Moorland Gold AM", 1.0, 8},
                                              {"Pulse 103 (plays 2% fast)", 1.02, 20}}};
    std::array<Broadcast, 3> shows;
    parallel_for(shows.size(), threads, [&](std::size_t i) {
        BroadcastConfig config;
        config.seconds = hours * 3600;
        config.speed = stations[i].speed;
        config.noise_db = stations[i].noise_db;
        shows[i] = make_broadcast(stations[i].name, seed + 100 + i, catalogue, unknown, config);
    });

    match.speeds = speed_grid(0.04);
    const Matcher matcher(index, match);
    std::array<std::vector<Play>, 3> logs;
    std::string log_csv;
    std::vector<Usage> logged;
    std::vector<Usage> actual;
    for (std::size_t i = 0; i < shows.size(); ++i) {
        start = std::chrono::steady_clock::now();
        StationMonitor monitor(matcher);
        monitor.push(shows[i].audio);
        logs[i] = monitor.finish();
        const double took = seconds_since(start);
        const LogQuality q = compare_with_truth(logs[i], shows[i].plays);
        std::printf("%s\n", shows[i].station.c_str());
        print_log(logs[i], index.tracks(), 6);
        std::printf(
            "  found %zu of %zu plays, %zu logged in error; start out by %.1f s, end by %.1f s "
            "(median)\n  %.0f minutes of audio in %.2f s on one core (%.0fx real time)\n\n",
            q.correct, q.true_plays, q.logged - q.correct, q.median_start_error, q.median_end_error,
            hours * 60, took, hours * 3600 / took);
        std::string text = play_log_csv(shows[i].station, logs[i], index.tracks());
        log_csv += i == 0 ? text : text.substr(text.find('\n') + 1);
        for (const Usage& u : usage_from_log(logs[i])) logged.push_back(u);
        for (const Usage& u : usage_from_truth(shows[i].plays)) actual.push_back(u);
    }

    const auto paid = share_fee(fee, merge_usage(logged));
    const auto correct = share_fee(fee, merge_usage(actual));
    std::printf("licence fee %s shared over %zu recordings by seconds on air\n",
                pounds(fee).c_str(), paid.size());
    for (std::size_t i = 0; i < std::min<std::size_t>(5, paid.size()); ++i) {
        const TrackInfo& t = index.tracks()[paid[i].usage.track];
        std::printf("  %9s  %u plays %5.0f s  %s, %s\n", pounds(paid[i].pence).c_str(),
                    paid[i].usage.plays, paid[i].usage.seconds, t.title.c_str(), t.artist.c_str());
    }
    const std::int64_t off = misallocated(paid, correct);
    std::printf("  paid to the wrong recording, against a perfect log: %s (%.2f%%)\n",
                pounds(off).c_str(), 100.0 * static_cast<double>(off) / static_cast<double>(fee));
    if (csv) write_text(*csv, log_csv);
    return 0;
}

int generate(Options& options, std::uint64_t seed, unsigned threads) {
    const fs::path out = options.required("--out");
    const std::size_t tracks = options.count("--tracks", 20, 2000);
    const double minutes = options.number("--minutes", 10, 1, 600);
    options.done();
    fs::create_directories(out);
    const auto catalogue = make_catalogue(seed, tracks);
    parallel_for(tracks, threads, [&](std::size_t i) {
        const auto path = out / (catalogue[i].info.isrc + ".wav");
        (void)unwrap(save_wav(path, {kSampleRate, render_track(catalogue[i])}));
    });
    std::string csv = "isrc,title,artist,file\n";
    for (const auto& t : catalogue) {
        csv += t.info.isrc + "," + csv_field(t.info.title) + "," + csv_field(t.info.artist) + "," +
               t.info.isrc + ".wav\n";
    }
    write_text(out / "catalogue.csv", csv);
    BroadcastConfig config;
    config.seconds = minutes * 60;
    const auto show = make_broadcast("Severn Sound FM", seed + 100, catalogue,
                                     make_catalogue(seed + 50, 10, 100, 200, 0), config);
    (void)unwrap(save_wav(out / "broadcast.wav", {kSampleRate, show.audio}));
    std::printf("wrote %zu recordings, catalogue.csv and broadcast.wav to %s\n", tracks,
                out.string().c_str());
    return 0;
}

/// Splits one CSV line; quotes may contain commas and doubled quotes.
std::vector<std::string> split_csv(const std::string& line) {
    std::vector<std::string> fields(1);
    bool quoted = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        const char c = line[i];
        if (c == '"') {
            if (quoted && i + 1 < line.size() && line[i + 1] == '"') {
                fields.back() += '"';
                ++i;
            } else {
                quoted = !quoted;
            }
        } else if (c == ',' && !quoted) {
            fields.emplace_back();
        } else if (c != '\r') {
            fields.back() += c;
        }
    }
    return fields;
}

int build_index(Options& options, unsigned threads) {
    const fs::path source = options.required("--catalogue");
    const fs::path out = options.required("--out");
    options.done();
    std::ifstream file(source);
    if (!file) throw std::runtime_error("cannot open " + source.string());
    std::vector<TrackInfo> tracks;
    std::vector<fs::path> paths;
    std::string line;
    for (std::size_t number = 1; std::getline(file, line); ++number) {
        if (number == 1 || line.empty()) continue;
        const auto f = split_csv(line);
        if (f.size() != 4 || f[0].empty()) {
            throw std::runtime_error(source.string() + ":" + std::to_string(number) +
                                     ": expected isrc,title,artist,file");
        }
        tracks.push_back({f[0], f[1], f[2], 0});
        paths.push_back(source.parent_path() / f[3]);
    }
    const auto index = unwrap(FingerprintIndex::build(
        std::move(tracks), [&paths](std::size_t i) { return unwrap(load_for_analysis(paths[i])); },
        threads));
    const std::size_t bytes = unwrap(index.save(out));
    std::printf("indexed %zu recordings, %zu landmarks, %.1f MB\n", index.tracks().size(),
                index.postings(), static_cast<double>(bytes) / 1e6);
    return 0;
}

int identify(Options& options, MatchConfig match) {
    const auto index = unwrap(FingerprintIndex::load(options.required("--index")));
    const auto clip = unwrap(load_for_analysis(options.required("--clip")));
    options.done();
    const auto found = Matcher(index, std::move(match)).identify(clip, 3);
    if (found.empty()) {
        std::puts("no match");
        return 1;
    }
    for (const Match& m : found) {
        const TrackInfo& t = index.tracks()[m.track];
        std::printf("%s  %s, %s  at %s  speed %.3f  votes %u  score %.0f\n", t.isrc.c_str(),
                    t.title.c_str(), t.artist.c_str(),
                    clock_time(frames_to_seconds(m.position)).c_str(), m.speed, m.votes, m.score);
    }
    return 0;
}

int monitor(Options& options, MatchConfig match) {
    const auto index = unwrap(FingerprintIndex::load(options.required("--index")));
    const auto audio = unwrap(load_for_analysis(options.required("--recording")));
    const std::string station = options.text("--station").value_or("Unnamed station");
    const auto csv = options.text("--csv");
    options.done();
    const Matcher matcher(index, std::move(match));
    StationMonitor watch(matcher);
    watch.push(audio);
    const auto plays = watch.finish();
    print_log(plays, index.tracks(), plays.size());
    if (csv) write_text(*csv, play_log_csv(station, plays, index.tracks()));
    return 0;
}

int evaluate(Options& options, std::uint64_t seed, unsigned threads) {
    const std::size_t tracks = options.count("--tracks", 300, 20000);
    const std::size_t clips = options.count("--clips", 200, 100000);
    options.done();
    const auto catalogue = make_catalogue(seed, tracks);
    const auto dev_outsiders = make_catalogue(seed + 60, 150, 100, 200, 0);
    const auto test_outsiders = make_catalogue(seed + 70, 150, 100, 200, 0);
    const auto index = index_catalogue(catalogue, threads);
    const Evaluation dev(catalogue, dev_outsiders, index, threads);
    const Thresholds limits = dev.calibrate(seed + 1, clips * 5);
    std::printf(
        "%zu recordings. Thresholds = highest score of %zu development clips that are not in the "
        "catalogue:\n  landmark score %.1f, with speed search %.1f, baseline correlation %.3f\n\n",
        tracks, clips * 5, limits.landmark_score, limits.landmark_score_speeds,
        limits.baseline_correlation);
    std::printf("%-32s %19s %19s %19s\n", "", "landmarks", "+ speed search", "band correlation");
    std::printf("%-32s %19s %19s %19s\n", "test clips", "right  wrong    ms", "right  wrong    ms",
                "right  wrong    ms");
    const auto show = [](const Outcome& o) {
        std::printf("  %5.1f%% %5zu %5.1f", 100 * o.accuracy(), o.wrong, o.milliseconds);
    };
    const Evaluation test(catalogue, test_outsiders, index, threads);
    for (const Condition& c : standard_conditions()) {
        const auto row = test.run(c, seed + 2, clips, limits);
        std::printf("%-32s", c.name.c_str());
        show(row.landmarks);
        show(row.landmarks_speeds);
        show(row.baseline);
        std::printf("\n");
    }
    const auto row = test.run_outsiders(seed + 3, clips * 5, limits);
    std::printf("\nfalse alarms on %zu test clips not in the catalogue: %zu, %zu, %zu\n", clips * 5,
                row.landmarks.wrong, row.landmarks_speeds.wrong, row.baseline.wrong);
    return 0;
}

int plot(Options& options, std::uint64_t seed) {
    const fs::path out = options.required("--out");
    options.done();
    const auto specs = make_catalogue(seed, 1);
    const Samples track = render_track(specs[0]);
    Condition damage;
    damage.processed = true;
    damage.speech_db = 3;
    damage.white_noise_db = 10;
    const Samples clean = degraded_clip(track, 30, Condition{}, 1);
    const auto before = find_peaks(clean);
    const auto after = find_peaks(degraded_clip(track, 30, damage, 1));
    const auto survives = [&before](const Peak& p) {
        return std::ranges::any_of(before, [&p](const Peak& q) {
            const auto gap =
                static_cast<std::int64_t>(p.frame) - static_cast<std::int64_t>(q.frame);
            return std::abs(gap) <= 1 && std::abs(p.bin - q.bin) <= 1.0F;
        });
    };
    constexpr double kWidth = 900;
    constexpr double kHeight = 380;
    std::ostringstream svg;
    svg << "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 980 470' font-family='sans-serif' "
           "font-size='13'><rect width='980' height='470' fill='#fff'/>";
    const auto x = [](const Peak& p) { return 50 + p.frame * kWidth / seconds_to_frames(10.0); };
    const auto y = [](const Peak& p) {
        return 20 + kHeight - static_cast<double>(p.bin) * kHeight / kBins;
    };
    for (int khz = 0; khz <= 4; ++khz) {
        const double at = 20 + kHeight - khz * kHeight / 4;
        svg << "<path d='M50 " << at << "H950' stroke='#ddd'/><text x='42' y='" << at + 4
            << "' text-anchor='end' fill='#444'>" << khz << "k</text>";
    }
    for (int s = 0; s <= 10; s += 2) {
        svg << "<text x='" << 50 + s * kWidth / 10 << "' y='420' text-anchor='middle' fill='#444'>"
            << s << " s</text>";
    }
    for (const Peak& p : before) {
        svg << "<circle cx='" << x(p) << "' cy='" << y(p)
            << "' r='5' fill='none' stroke='#1f4e79' stroke-width='1.3'/>";
    }
    std::size_t kept = 0;
    for (const Peak& p : after) {
        const bool same = survives(p);
        kept += same ? 1 : 0;
        svg << "<circle cx='" << x(p) << "' cy='" << y(p) << "' r='2.4' fill='"
            << (same ? "#c2410c" : "#b5b5b5") << "'/>";
    }
    svg << "<text x='50' y='450' fill='#222'>Rings: " << before.size()
        << " peaks of the clean recording. Dots: " << after.size()
        << " peaks after processing, a voice and noise. Orange: " << kept
        << " in the same place.</text></svg>\n";
    write_text(out, svg.str());
    std::printf("%zu of %zu peaks found again\n", kept, before.size());
    return 0;
}

int run(int argc, char** argv) {
    const std::string_view command = argc > 1 ? argv[1] : "";
    if (command.empty() || command == "help" || command == "--help") {
        std::cout << kUsage;
        return command.empty() ? 2 : 0;
    }
    Options options(argc, argv);
    const auto seed = static_cast<std::uint64_t>(options.number("--seed", 7, 0, 1e15));
    const auto threads = static_cast<unsigned>(
        options.count("--threads", std::max(1U, std::thread::hardware_concurrency()), 256));
    MatchConfig match;
    match.min_score = options.number("--min-score", match.min_score, 0, 1000);
    if (options.text("--speeds")) match.speeds = speed_grid(0.04);
    if (command == "demo") return demo(options, seed, threads, match);
    if (command == "generate") return generate(options, seed, threads);
    if (command == "index") return build_index(options, threads);
    if (command == "identify") return identify(options, match);
    if (command == "monitor") return monitor(options, match);
    if (command == "eval") return evaluate(options, seed, threads);
    if (command == "plot") return plot(options, seed);
    throw UsageError("unknown command: " + std::string(command));
}

}  // namespace

int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const UsageError& e) {
        std::cerr << "error: " << e.what() << "\n\n" << kUsage;
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "error: " << e.what() << "\n";
        return 1;
    }
}
