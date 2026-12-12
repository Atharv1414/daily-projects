#pragma once

#include <cstdint>
#include <random>
#include <vector>

#include "rte/route.hpp"
#include "rte/update_stream.hpp"

namespace rte {

struct ScenarioConfig {
    std::size_t prefixes = 200'000;  ///< distinct globally routed prefixes
    std::size_t updates = 150'000;   ///< churn events after the initial load
    std::uint64_t seed = 7;
    double duration_seconds = 7'200.0;  ///< the churn window
    std::size_t flapping_prefixes = 300;
    double peer_reset_at = 3'600.0;  ///< transit B session resets here (<0: never)
    double noise_rate = 0.01;        ///< share of bad announcements
};

/// A synthetic, deterministic view of one edge router at Fenwire Broadband
/// (an invented UK ISP, AS64500): two transit providers, an exchange route
/// server, a private peer, two customers and an iBGP route reflector.
struct Scenario {
    std::vector<Peer> peers;
    std::vector<Event> initial;  ///< the table dump each peer sends on connect
    std::vector<Event> updates;  ///< time-ordered churn
    std::vector<Prefix> origin_prefixes;
};

/// The prefix-length mix of a real IPv4 table (about 60% /24s, peaks at /16,
/// /20 and /22), used so that DIR-24-8 and Poptrie see realistic structure.
[[nodiscard]] int sample_prefix_length(std::mt19937_64& rng);

[[nodiscard]] Scenario generate_scenario(const ScenarioConfig& config);

/// Peer ids used by the scenario.
namespace peers {
inline constexpr PeerId kTransitA = 1;
inline constexpr PeerId kTransitB = 2;
inline constexpr PeerId kRouteServer = 3;
inline constexpr PeerId kPrivatePeer = 4;
inline constexpr PeerId kCustomerSchools = 5;
inline constexpr PeerId kCustomerHosting = 6;
inline constexpr PeerId kReflector = 7;
}  // namespace peers

}  // namespace rte
