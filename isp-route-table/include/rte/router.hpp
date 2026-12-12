#pragma once

#include <cstdint>
#include <functional>
#include <span>
#include <vector>

#include "rte/fib.hpp"
#include "rte/rib.hpp"
#include "rte/update_stream.hpp"

namespace rte {

struct RouterConfig {
    /// Stream time between FIB batches. Real routers batch for 10-50 ms;
    /// longer batches coalesce more churn but delay convergence.
    double batch_interval_seconds = 0.05;
    double damping_scan_seconds = 30.0;
    ImportPolicy policy;
    DampingConfig damping;
};

struct ReplayStats {
    std::size_t events = 0;
    std::size_t batches = 0;
    std::size_t rib_changes = 0;  ///< next-hop changes before coalescing
    std::size_t fib_changes = 0;  ///< after coalescing
    std::size_t entries_written = 0;
    std::size_t damped_releases = 0;
    std::size_t peer_resets = 0;
    std::vector<double> batch_apply_us;  ///< one per non-empty batch
    std::size_t max_batch = 0;
    double wall_seconds = 0.0;
};

/// Control plane: feeds events into the RIB, releases damped routes, and
/// pushes coalesced changes into the FIB at the batch interval.
class Router {
  public:
    explicit Router(std::span<const Peer> peers, RouterConfig config = {});

    /// Loads table dumps and builds the FIB in one go.
    void load(std::span<const Event> initial);
    /// Replays a time-ordered stream. `on_batch` runs after each FIB publish.
    ReplayStats replay(std::span<const Event> events,
                       const std::function<void(const FibApplyStats&)>& on_batch = {});

    /// Applies one event to the RIB only.
    UpdateOutcome handle(const Event& event);

    [[nodiscard]] Rib& rib() noexcept { return rib_; }
    [[nodiscard]] const Rib& rib() const noexcept { return rib_; }
    [[nodiscard]] Fib& fib() noexcept { return fib_; }

  private:
    RouterConfig config_;
    Rib rib_;
    Fib fib_;
};

/// p-th percentile (0-100) of a sample, by nearest rank. Empty -> 0.
[[nodiscard]] double percentile(std::vector<double> values, double p);

}  // namespace rte
