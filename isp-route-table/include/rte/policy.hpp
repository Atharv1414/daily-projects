#pragma once

#include <array>
#include <cstdint>
#include <string_view>

#include "rte/route.hpp"

namespace rte {

enum class RejectReason : std::uint8_t {
    None,
    Martian,          ///< private, reserved or documentation space
    TooSpecific,      ///< longer than the eBGP limit (/24 by convention)
    AsLoop,           ///< our own AS appears in the path
    EmptyAsPath,      ///< an eBGP neighbour must prepend its own AS
    FirstAsMismatch,  ///< the first AS is not the neighbour's AS
    DefaultRoute,     ///< 0.0.0.0/0 is not accepted from peers or customers
    PathTooLong,      ///< absurd paths are usually leaks or attacks
};
inline constexpr std::size_t kRejectReasonCount = 8;

std::string_view to_string(RejectReason reason) noexcept;

struct ImportPolicy {
    Asn local_as = 64500;
    int max_ebgp_length = 24;
    std::size_t max_as_path_length = 50;
    bool reject_martians = true;
    bool accept_default_from_transit = true;
};

/// True for prefixes inside space that must never appear in the global table
/// (RFC 1918, RFC 6598, loopback, link-local, documentation, multicast, ...).
[[nodiscard]] bool is_martian(const Prefix& prefix) noexcept;

/// Inbound filter applied to every announcement before it reaches the RIB.
[[nodiscard]] RejectReason check_import(const Prefix& prefix, const PathAttributes& attrs,
                                        const Peer& peer, const ImportPolicy& policy) noexcept;

}  // namespace rte
