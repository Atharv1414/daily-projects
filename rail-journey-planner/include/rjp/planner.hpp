#pragma once

#include <cstdint>
#include <memory>
#include <mutex>
#include <optional>
#include <span>
#include <vector>

#include "rjp/journey.hpp"

namespace rjp {

enum class Algorithm { Csa, Raptor };

struct BatchResult {
    std::vector<std::optional<Journey>> journeys;  ///< Same order as the queries.
    std::uint64_t snapshot_version = 0;            ///< Timetable version used for all of them.
};

/// Thread-safe front door. Holds the current timetable as an immutable snapshot:
/// `publish` swaps in a new one (for example after a disruption), while queries that
/// already started keep the snapshot they began with. Batch queries fan out over
/// `std::jthread` workers, each with its own algorithm scratch space.
class JourneyPlanner {
  public:
    explicit JourneyPlanner(Network initial);

    /// Atomically replaces the timetable; returns the new version number.
    std::uint64_t publish(Network next);

    [[nodiscard]] std::shared_ptr<const Network> snapshot() const;
    [[nodiscard]] std::uint64_t version() const;

    [[nodiscard]] std::optional<Journey> plan(const Query& q,
                                              Algorithm algo = Algorithm::Raptor) const;

    /// Runs every query against one snapshot. `threads` = 0 means hardware concurrency.
    [[nodiscard]] BatchResult plan_batch(std::span<const Query> queries, unsigned threads,
                                         Algorithm algo = Algorithm::Raptor) const;

  private:
    struct Snapshot {
        std::shared_ptr<const Network> network;
        std::uint64_t version = 0;
    };
    [[nodiscard]] Snapshot current() const;

    mutable std::mutex mutex_;
    Snapshot snap_;
};

}  // namespace rjp
