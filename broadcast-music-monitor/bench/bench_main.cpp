// Timings for the stages that decide how many stations one machine can follow.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <thread>
#include <vector>

#include "bmm/index.hpp"
#include "bmm/matcher.hpp"
#include "bmm/monitor.hpp"
#include "bmm/synth.hpp"

namespace {

template <typename F>
double best_seconds(int rounds, F&& work) {
    double best = 1e9;
    for (int i = 0; i < rounds; ++i) {
        const auto start = std::chrono::steady_clock::now();
        work();
        best = std::min(
            best, std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count());
    }
    return best;
}

}  // namespace

int main() {
    using namespace bmm;
    const unsigned cores = std::max(1U, std::thread::hardware_concurrency());
    const auto specs = make_catalogue(7, 400);
    const Samples track = render_track(specs[0]);
    const double seconds = static_cast<double>(track.size()) / kSampleRate;

    std::vector<Peak> peaks;
    const double analysis = best_seconds(5, [&] { peaks = find_peaks(track); });
    std::printf("spectrogram + peaks     %8.0fx real time on one core\n\n", seconds / analysis);

    std::printf("%10s %12s %10s %16s %18s\n", "tracks", "landmarks", "index MB", "6 s query ms",
                "with 17 speeds ms");
    const auto marks = pair_peaks(peaks);
    const std::span<const Landmark> query(marks.data(), std::min<std::size_t>(1100, marks.size()));
    std::vector<std::vector<Landmark>> all(specs.size());
    std::vector<TrackInfo> infos(specs.size());
    parallel_for(specs.size(), cores, [&](std::size_t i) {
        infos[i] = specs[i].info;
        infos[i].frames = static_cast<std::uint32_t>(specs[i].seconds * kFramesPerSecond) + 1;
        all[i] = pair_peaks(find_peaks(render_track(specs[i])));
    });
    for (const std::size_t n : {std::size_t{100}, std::size_t{200}, std::size_t{400}}) {
        const auto index = FingerprintIndex::build_from_landmarks(
            {infos.begin(), infos.begin() + static_cast<std::ptrdiff_t>(n)},
            std::span(all).first(n));
        if (!index) return 1;
        const Matcher matcher(index.value());
        const double one = best_seconds(20, [&] { (void)matcher.match(query); });
        const double many = best_seconds(5, [&] {
            for (const double s : speed_grid(0.04)) (void)matcher.candidates(query, s, 1);
        });
        std::printf("%10zu %12zu %10.1f %16.2f %18.2f\n", n, index.value().postings(),
                    static_cast<double>(index.value().memory_bytes()) / 1e6, one * 1e3, many * 1e3);
    }
    return 0;
}
