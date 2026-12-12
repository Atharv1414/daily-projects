#pragma once

#include <cstdint>
#include <unordered_map>
#include <vector>

#include "rte/route.hpp"

namespace rte {

/// RFC 2439 route-flap damping parameters (Cisco-style defaults).
struct DampingConfig {
    bool enabled = true;
    double withdraw_penalty = 1000.0;
    double attribute_change_penalty = 500.0;
    double suppress_threshold = 2000.0;
    double reuse_threshold = 750.0;
    double half_life_seconds = 900.0;
    double max_suppress_seconds = 3600.0;

    /// Ceiling so that a route that flapped for hours still comes back within
    /// max_suppress_seconds of going quiet.
    [[nodiscard]] double max_penalty() const noexcept;
};

/// Tracks a figure of merit per (peer, prefix). Penalties decay exponentially
/// with the configured half-life; a route is suppressed once its penalty
/// crosses the suppress threshold and reused once it decays below reuse.
class FlapDamper {
  public:
    explicit FlapDamper(DampingConfig config = {}) : config_(config) {}

    struct Key {
        PeerId peer = 0;
        Prefix prefix;
        friend bool operator==(const Key&, const Key&) = default;
    };

    /// Records a withdrawal. Returns true when the route is (now) suppressed.
    bool record_withdraw(const Key& key, double now);
    /// Records an announcement whose attributes changed.
    bool record_change(const Key& key, double now);
    /// Current suppression state after decay.
    [[nodiscard]] bool is_suppressed(const Key& key, double now);
    [[nodiscard]] double penalty(const Key& key, double now);

    /// Suppressed keys whose penalty has decayed below reuse; they are marked
    /// unsuppressed. Entries whose penalty is negligible are forgotten.
    std::vector<Key> collect_reusable(double now);

    [[nodiscard]] std::size_t tracked() const noexcept { return states_.size(); }
    [[nodiscard]] std::size_t suppressed_count() const noexcept;
    [[nodiscard]] const DampingConfig& config() const noexcept { return config_; }

  private:
    struct State {
        double penalty = 0.0;
        double updated = 0.0;
        bool suppressed = false;
    };
    struct KeyHash {
        std::size_t operator()(const Key& k) const noexcept {
            return PrefixHash{}(k.prefix) ^
                   (static_cast<std::size_t>(k.peer) * 0x9E3779B97F4A7C15ULL);
        }
    };

    void decay(State& state, double now) const noexcept;
    bool add_penalty(const Key& key, double amount, double now);

    DampingConfig config_;
    std::unordered_map<Key, State, KeyHash> states_;
};

}  // namespace rte
