#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "rte/ipv4.hpp"

namespace rte {

using PeerId = std::uint32_t;
using Asn = std::uint32_t;

/// Compact index into the next-hop table. 0 means "no route" (drop).
using NextHopIndex = std::uint16_t;
inline constexpr NextHopIndex kNoRoute = 0;

enum class Origin : std::uint8_t { Igp = 0, Egp = 1, Incomplete = 2 };
enum class PeerType : std::uint8_t { Ebgp, Ibgp };

/// Commercial relationship with a neighbour (Gao-Rexford). It sets the default
/// local preference: customers pay us, peers are free, transit costs us money.
enum class Relationship : std::uint8_t { Customer, Peering, Transit, Internal };

[[nodiscard]] constexpr std::uint32_t default_local_pref(Relationship r) noexcept {
    switch (r) {
        case Relationship::Customer:
            return 200;
        case Relationship::Peering:
            return 150;
        case Relationship::Transit:
            return 100;
        case Relationship::Internal:
            return 100;
    }
    return 100;
}

struct Peer {
    PeerId id = 0;
    std::string name;
    Asn asn = 0;
    PeerType type = PeerType::Ebgp;
    Relationship relationship = Relationship::Transit;
    Addr router_id = 0;
    std::uint32_t max_prefixes = 0;  ///< 0 = unlimited
    std::uint32_t igp_cost = 0;      ///< cost to reach this peer's next hops
};

struct PathAttributes {
    Addr next_hop = 0;
    std::vector<Asn> as_path;
    std::uint32_t local_pref = 0;  ///< 0 = take the peer's default
    std::uint32_t med = 0;
    Origin origin = Origin::Igp;

    friend bool operator==(const PathAttributes&, const PathAttributes&) = default;
};

/// One candidate path for a prefix, learned from one peer.
struct Route {
    Prefix prefix;
    PeerId peer = 0;
    PeerType peer_type = PeerType::Ebgp;
    Addr router_id = 0;
    std::uint32_t igp_cost = 0;
    PathAttributes attrs;
    bool suppressed = false;  ///< hidden by route-flap damping

    [[nodiscard]] Asn neighbour_as() const noexcept {
        return attrs.as_path.empty() ? Asn{0} : attrs.as_path.front();
    }
};

std::string_view to_string(Origin origin) noexcept;
std::string_view to_string(Relationship relationship) noexcept;

}  // namespace rte
