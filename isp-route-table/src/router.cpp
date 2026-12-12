#include "rte/router.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>

namespace rte {

Router::Router(std::span<const Peer> peers, RouterConfig config)
    : config_(config), rib_(config.policy, config.damping) {
    for (const auto& p : peers) {
        rib_.add_peer(p);
    }
}

UpdateOutcome Router::handle(const Event& event) {
    switch (event.kind) {
        case Event::Kind::Announce:
            return rib_.announce(event.peer, event.prefix, event.attrs, event.time);
        case Event::Kind::Withdraw:
            return rib_.withdraw(event.peer, event.prefix, event.time);
        case Event::Kind::PeerDown:
            (void)rib_.peer_down(event.peer, event.time);
            return UpdateOutcome::PeerDown;
        case Event::Kind::PeerUp:
            rib_.peer_up(event.peer);
            return UpdateOutcome::Installed;
    }
    return UpdateOutcome::Rejected;
}

void Router::load(std::span<const Event> initial) {
    for (const auto& e : initial) {
        (void)handle(e);
    }
    (void)rib_.drain_changes();
    fib_.load(rib_);
}

ReplayStats Router::replay(std::span<const Event> events,
                           const std::function<void(const FibApplyStats&)>& on_batch) {
    const auto wall_start = std::chrono::steady_clock::now();
    const auto changes_before = rib_.stats().next_hop_changes;
    ReplayStats stats;
    if (events.empty()) {
        return stats;
    }
    double batch_deadline = events.front().time + config_.batch_interval_seconds;
    double next_damping_scan = events.front().time + config_.damping_scan_seconds;
    const auto flush = [&] {
        const auto changes = rib_.drain_changes();
        if (changes.empty()) {
            return;
        }
        const auto applied = fib_.apply(changes);
        ++stats.batches;
        stats.fib_changes += changes.size();
        stats.entries_written += applied.entries_written;
        stats.max_batch = std::max(stats.max_batch, changes.size());
        stats.batch_apply_us.push_back(applied.apply_us);
        if (on_batch) {
            on_batch(applied);
        }
    };
    for (const auto& e : events) {
        while (e.time >= batch_deadline) {
            flush();
            batch_deadline += config_.batch_interval_seconds;
            if (batch_deadline < e.time) {  // skip quiet periods in one step
                batch_deadline =
                    e.time - std::fmod(e.time - batch_deadline, config_.batch_interval_seconds) +
                    config_.batch_interval_seconds;
            }
        }
        if (e.time >= next_damping_scan) {
            stats.damped_releases += rib_.release_damped(e.time);
            next_damping_scan = e.time + config_.damping_scan_seconds;
        }
        if (e.kind == Event::Kind::PeerDown) {
            ++stats.peer_resets;
        }
        (void)handle(e);
        ++stats.events;
    }
    flush();
    stats.rib_changes = static_cast<std::size_t>(rib_.stats().next_hop_changes - changes_before);
    stats.wall_seconds =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - wall_start).count();
    return stats;
}

double percentile(std::vector<double> values, double p) {
    if (values.empty()) {
        return 0.0;
    }
    std::sort(values.begin(), values.end());
    const double rank = std::ceil(p / 100.0 * static_cast<double>(values.size()));
    const auto index = static_cast<std::size_t>(std::max(1.0, rank)) - 1;
    return values[std::min(index, values.size() - 1)];
}

}  // namespace rte
