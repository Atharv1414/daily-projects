#pragma once

#include <array>
#include <cstdint>
#include <optional>
#include <span>
#include <unordered_map>
#include <vector>

#include "rte/best_path.hpp"
#include "rte/damping.hpp"
#include "rte/policy.hpp"
#include "rte/route.hpp"

namespace rte {

/// Interns next-hop addresses into 16-bit indices so that the forwarding
/// tables store 2 bytes per entry. Index 0 is reserved for "no route".
class NextHopTable {
  public:
    NextHopTable() : addrs_{0} {}
    [[nodiscard]] NextHopIndex intern(Addr next_hop);
    [[nodiscard]] Addr address(NextHopIndex index) const { return addrs_.at(index); }
    [[nodiscard]] std::size_t size() const noexcept { return addrs_.size(); }

  private:
    std::vector<Addr> addrs_;
    std::unordered_map<Addr, NextHopIndex> index_;
};

/// A forwarding change produced by the RIB: what the FIB must do.
struct FibChange {
    Prefix prefix;
    NextHopIndex old_next_hop = kNoRoute;
    NextHopIndex new_next_hop = kNoRoute;
};

enum class UpdateOutcome : std::uint8_t {
    Installed,  ///< became (or stayed) the best path
    Backup,     ///< accepted but not best
    Withdrawn,
    Rejected,    ///< import policy said no; see last_reject()
    Suppressed,  ///< accepted but hidden by flap damping
    UnknownPeer,
    PeerDown,   ///< the peer is not established
    MaxPrefix,  ///< the peer exceeded its limit and was torn down
    NotFound,   ///< withdraw of a route we never had
};
inline constexpr std::size_t kOutcomeCount = 9;
std::string_view to_string(UpdateOutcome outcome) noexcept;

struct RibStats {
    std::uint64_t announcements = 0;
    std::uint64_t withdrawals = 0;
    std::uint64_t best_path_changes = 0;
    std::uint64_t next_hop_changes = 0;  ///< before coalescing
    std::array<std::uint64_t, kOutcomeCount> outcomes{};
    std::array<std::uint64_t, kRejectReasonCount> rejects{};
    std::array<std::uint64_t, 9> decided_by{};  ///< indexed by DecisionStep
};

/// Loc-RIB: every candidate path per prefix (one per peer, i.e. the merged
/// Adj-RIBs-In), the best path, and a coalescing buffer of FIB changes. A
/// prefix that flaps ten times between two drains produces one change, or
/// none if it ends where it started.
class Rib {
  public:
    explicit Rib(ImportPolicy policy = {}, DampingConfig damping = {});

    void add_peer(Peer peer);
    [[nodiscard]] const Peer* peer(PeerId id) const noexcept;
    [[nodiscard]] bool peer_established(PeerId id) const noexcept;
    /// Brings a peer back after a session reset.
    void peer_up(PeerId id);

    UpdateOutcome announce(PeerId peer, const Prefix& prefix, PathAttributes attrs, double now);
    UpdateOutcome withdraw(PeerId peer, const Prefix& prefix, double now);
    /// Session loss: every route from the peer is withdrawn at once.
    std::size_t peer_down(PeerId peer, double now);
    /// Re-evaluates routes whose damping penalty has decayed. Returns how many.
    std::size_t release_damped(double now);

    /// FIB changes since the last drain, with no-op changes removed.
    [[nodiscard]] std::vector<FibChange> drain_changes();
    [[nodiscard]] std::size_t pending_changes() const noexcept { return pending_.size(); }

    [[nodiscard]] std::span<const Route> candidates(const Prefix& prefix) const noexcept;
    [[nodiscard]] const Route* best(const Prefix& prefix) const noexcept;
    [[nodiscard]] std::optional<DecisionStep> best_reason(const Prefix& prefix) const noexcept;
    [[nodiscard]] NextHopIndex best_next_hop(const Prefix& prefix) const noexcept;
    [[nodiscard]] std::size_t prefix_count() const noexcept { return entries_.size(); }
    [[nodiscard]] std::size_t path_count() const noexcept;
    [[nodiscard]] std::size_t peer_prefix_count(PeerId peer) const noexcept;

    /// Every prefix with a best path and its next hop (for full FIB builds).
    template <typename F>
    void for_each_best(F&& visit) const {
        for (const auto& [prefix, entry] : entries_) {
            if (entry.best_nh != kNoRoute) {
                visit(prefix, entry.best_nh);
            }
        }
    }

    [[nodiscard]] const NextHopTable& next_hops() const noexcept { return next_hops_; }
    [[nodiscard]] const RibStats& stats() const noexcept { return stats_; }
    [[nodiscard]] RejectReason last_reject() const noexcept { return last_reject_; }
    [[nodiscard]] const FlapDamper& damper() const noexcept { return damper_; }

  private:
    struct Entry {
        std::vector<Route> routes;
        NextHopIndex best_nh = kNoRoute;
        int best_index = -1;
        PeerId best_peer = 0;  ///< kept by value: the index is stale once a route is erased
        DecisionStep reason = DecisionStep::Identical;
    };
    struct PeerState {
        Peer config;
        bool established = true;
        std::size_t prefixes = 0;
    };

    void reselect(const Prefix& prefix, Entry& entry);
    void record_change(const Prefix& prefix, NextHopIndex before, NextHopIndex after);
    UpdateOutcome outcome_for(const Entry& entry, PeerId peer) const noexcept;
    UpdateOutcome count(UpdateOutcome outcome) noexcept;

    ImportPolicy policy_;
    FlapDamper damper_;
    NextHopTable next_hops_;
    std::unordered_map<PeerId, PeerState> peers_;
    std::unordered_map<Prefix, Entry, PrefixHash> entries_;
    std::unordered_map<Prefix, FibChange, PrefixHash> pending_;
    RibStats stats_;
    RejectReason last_reject_ = RejectReason::None;
};

}  // namespace rte
