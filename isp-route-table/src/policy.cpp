#include "rte/policy.hpp"

#include <algorithm>

namespace rte {

std::string_view to_string(RejectReason reason) noexcept {
    switch (reason) {
        case RejectReason::None:
            return "accepted";
        case RejectReason::Martian:
            return "martian";
        case RejectReason::TooSpecific:
            return "too-specific";
        case RejectReason::AsLoop:
            return "as-loop";
        case RejectReason::EmptyAsPath:
            return "empty-as-path";
        case RejectReason::FirstAsMismatch:
            return "first-as-mismatch";
        case RejectReason::DefaultRoute:
            return "default-route";
        case RejectReason::PathTooLong:
            return "path-too-long";
    }
    return "unknown";
}

namespace {

constexpr std::array kMartians = {
    make_prefix(make_addr(0, 0, 0, 0), 8),        // "this" network
    make_prefix(make_addr(10, 0, 0, 0), 8),       // RFC 1918
    make_prefix(make_addr(100, 64, 0, 0), 10),    // RFC 6598 carrier-grade NAT
    make_prefix(make_addr(127, 0, 0, 0), 8),      // loopback
    make_prefix(make_addr(169, 254, 0, 0), 16),   // link-local
    make_prefix(make_addr(172, 16, 0, 0), 12),    // RFC 1918
    make_prefix(make_addr(192, 0, 2, 0), 24),     // TEST-NET-1
    make_prefix(make_addr(192, 168, 0, 0), 16),   // RFC 1918
    make_prefix(make_addr(198, 18, 0, 0), 15),    // benchmarking
    make_prefix(make_addr(198, 51, 100, 0), 24),  // TEST-NET-2
    make_prefix(make_addr(203, 0, 113, 0), 24),   // TEST-NET-3
    make_prefix(make_addr(224, 0, 0, 0), 4),      // multicast
    make_prefix(make_addr(240, 0, 0, 0), 4),      // reserved
};

}  // namespace

bool is_martian(const Prefix& prefix) noexcept {
    if (prefix.length == 0) {
        return false;  // the default route is handled by its own rule
    }
    return std::any_of(kMartians.begin(), kMartians.end(), [&](const Prefix& m) {
        // Inside a martian block, or a covering aggregate that swallows one.
        return m.contains(prefix) || prefix.contains(m);
    });
}

RejectReason check_import(const Prefix& prefix, const PathAttributes& attrs, const Peer& peer,
                          const ImportPolicy& policy) noexcept {
    if (prefix.length == 0) {
        const bool allowed =
            policy.accept_default_from_transit && peer.relationship == Relationship::Transit;
        if (!allowed) {
            return RejectReason::DefaultRoute;
        }
    }
    if (policy.reject_martians && is_martian(prefix)) {
        return RejectReason::Martian;
    }
    if (std::find(attrs.as_path.begin(), attrs.as_path.end(), policy.local_as) !=
        attrs.as_path.end()) {
        return RejectReason::AsLoop;
    }
    if (attrs.as_path.size() > policy.max_as_path_length) {
        return RejectReason::PathTooLong;
    }
    if (peer.type == PeerType::Ebgp) {
        if (prefix.length > policy.max_ebgp_length) {
            return RejectReason::TooSpecific;
        }
        if (attrs.as_path.empty()) {
            return RejectReason::EmptyAsPath;
        }
        if (attrs.as_path.front() != peer.asn) {
            return RejectReason::FirstAsMismatch;
        }
    }
    return RejectReason::None;
}

}  // namespace rte
