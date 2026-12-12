#include "rte/rib.hpp"

#include <algorithm>
#include <stdexcept>

namespace rte {

std::string_view to_string(UpdateOutcome outcome) noexcept {
    switch (outcome) {
        case UpdateOutcome::Installed:
            return "installed";
        case UpdateOutcome::Backup:
            return "backup";
        case UpdateOutcome::Withdrawn:
            return "withdrawn";
        case UpdateOutcome::Rejected:
            return "rejected";
        case UpdateOutcome::Suppressed:
            return "suppressed";
        case UpdateOutcome::UnknownPeer:
            return "unknown-peer";
        case UpdateOutcome::PeerDown:
            return "peer-down";
        case UpdateOutcome::MaxPrefix:
            return "max-prefix";
        case UpdateOutcome::NotFound:
            return "not-found";
    }
    return "unknown";
}

NextHopIndex NextHopTable::intern(Addr next_hop) {
    if (const auto it = index_.find(next_hop); it != index_.end()) {
        return it->second;
    }
    if (addrs_.size() > 0xFFFFU) {
        throw std::length_error("next-hop table full (65,535 next hops)");
    }
    const auto index = static_cast<NextHopIndex>(addrs_.size());
    addrs_.push_back(next_hop);
    index_.emplace(next_hop, index);
    return index;
}

Rib::Rib(ImportPolicy policy, DampingConfig damping) : policy_(policy), damper_(damping) {}

void Rib::add_peer(Peer peer) {
    const auto id = peer.id;
    peers_[id] = PeerState{std::move(peer), true, 0};
}

const Peer* Rib::peer(PeerId id) const noexcept {
    const auto it = peers_.find(id);
    return it == peers_.end() ? nullptr : &it->second.config;
}

bool Rib::peer_established(PeerId id) const noexcept {
    const auto it = peers_.find(id);
    return it != peers_.end() && it->second.established;
}

void Rib::peer_up(PeerId id) {
    if (auto it = peers_.find(id); it != peers_.end()) {
        it->second.established = true;
    }
}

UpdateOutcome Rib::count(UpdateOutcome outcome) noexcept {
    ++stats_.outcomes[static_cast<std::size_t>(outcome)];
    return outcome;
}

UpdateOutcome Rib::outcome_for(const Entry& entry, PeerId peer) const noexcept {
    for (std::size_t i = 0; i < entry.routes.size(); ++i) {
        if (entry.routes[i].peer == peer) {
            if (entry.routes[i].suppressed) {
                return UpdateOutcome::Suppressed;
            }
            return static_cast<int>(i) == entry.best_index ? UpdateOutcome::Installed
                                                           : UpdateOutcome::Backup;
        }
    }
    return UpdateOutcome::Withdrawn;
}

void Rib::record_change(const Prefix& prefix, NextHopIndex before, NextHopIndex after) {
    ++stats_.next_hop_changes;
    auto [it, inserted] = pending_.try_emplace(prefix, FibChange{prefix, before, after});
    if (!inserted) {
        it->second.new_next_hop = after;  // keep the original "before"
    }
}

void Rib::reselect(const Prefix& prefix, Entry& entry) {
    const NextHopIndex before = entry.best_nh;
    const PeerId before_peer = entry.best_peer;
    const bool had_best = entry.best_index >= 0;

    const auto selection = select_best(entry.routes);
    if (selection) {
        const auto& winner = entry.routes[selection->index];
        entry.best_index = static_cast<int>(selection->index);
        entry.best_nh = next_hops_.intern(winner.attrs.next_hop);
        entry.best_peer = winner.peer;
        entry.reason = selection->decided_by;
        ++stats_.decided_by[static_cast<std::size_t>(selection->decided_by)];
    } else {
        entry.best_index = -1;
        entry.best_nh = kNoRoute;
        entry.best_peer = 0;
        entry.reason = DecisionStep::Identical;
    }
    const bool has_best = entry.best_index >= 0;
    if (had_best != has_best || before_peer != entry.best_peer) {
        ++stats_.best_path_changes;
    }
    if (before != entry.best_nh) {
        record_change(prefix, before, entry.best_nh);
    }
}

UpdateOutcome Rib::announce(PeerId peer_id, const Prefix& prefix, PathAttributes attrs,
                            double now) {
    ++stats_.announcements;
    const auto peer_it = peers_.find(peer_id);
    if (peer_it == peers_.end()) {
        return count(UpdateOutcome::UnknownPeer);
    }
    auto& peer_state = peer_it->second;
    if (!peer_state.established) {
        return count(UpdateOutcome::PeerDown);
    }
    const auto& peer = peer_state.config;
    last_reject_ = check_import(prefix, attrs, peer, policy_);
    if (last_reject_ != RejectReason::None) {
        ++stats_.rejects[static_cast<std::size_t>(last_reject_)];
        // "Treat as withdraw" (RFC 7606 spirit): a bad update replaces, and
        // therefore removes, whatever the peer told us before.
        if (const auto it = entries_.find(prefix); it != entries_.end()) {
            const bool had = std::any_of(it->second.routes.begin(), it->second.routes.end(),
                                         [&](const Route& r) { return r.peer == peer_id; });
            if (had) {
                (void)withdraw(peer_id, prefix, now);
                --stats_.withdrawals;
                --stats_.outcomes[static_cast<std::size_t>(UpdateOutcome::Withdrawn)];
            }
        }
        return count(UpdateOutcome::Rejected);
    }
    if (attrs.local_pref == 0) {
        attrs.local_pref = default_local_pref(peer.relationship);
    }

    auto& entry = entries_[prefix];
    const FlapDamper::Key key{peer_id, prefix};
    const bool damp = peer.type == PeerType::Ebgp;
    auto existing = std::find_if(entry.routes.begin(), entry.routes.end(),
                                 [&](const Route& r) { return r.peer == peer_id; });
    if (existing != entry.routes.end()) {
        if (existing->attrs == attrs) {
            return count(outcome_for(entry, peer_id));  // duplicate: nothing to do
        }
        existing->attrs = std::move(attrs);
        existing->suppressed = damp && damper_.record_change(key, now);
    } else {
        if (peer.max_prefixes != 0 && peer_state.prefixes + 1 > peer.max_prefixes) {
            if (entry.routes.empty()) {
                entries_.erase(prefix);
            }
            (void)peer_down(peer_id, now);
            return count(UpdateOutcome::MaxPrefix);
        }
        Route route;
        route.prefix = prefix;
        route.peer = peer_id;
        route.peer_type = peer.type;
        route.router_id = peer.router_id;
        route.igp_cost = peer.igp_cost;
        route.attrs = std::move(attrs);
        route.suppressed = damp && damper_.is_suppressed(key, now);
        entry.routes.push_back(std::move(route));
        ++peer_state.prefixes;
    }
    reselect(prefix, entry);
    return count(outcome_for(entry, peer_id));
}

UpdateOutcome Rib::withdraw(PeerId peer_id, const Prefix& prefix, double now) {
    ++stats_.withdrawals;
    const auto peer_it = peers_.find(peer_id);
    if (peer_it == peers_.end()) {
        return count(UpdateOutcome::UnknownPeer);
    }
    const auto it = entries_.find(prefix);
    if (it == entries_.end()) {
        return count(UpdateOutcome::NotFound);
    }
    auto& entry = it->second;
    const auto route = std::find_if(entry.routes.begin(), entry.routes.end(),
                                    [&](const Route& r) { return r.peer == peer_id; });
    if (route == entry.routes.end()) {
        return count(UpdateOutcome::NotFound);
    }
    if (route->peer_type == PeerType::Ebgp) {
        (void)damper_.record_withdraw(FlapDamper::Key{peer_id, prefix}, now);
    }
    entry.routes.erase(route);
    --peer_it->second.prefixes;
    reselect(prefix, entry);
    if (entry.routes.empty()) {
        entries_.erase(it);
    }
    return count(UpdateOutcome::Withdrawn);
}

std::size_t Rib::peer_down(PeerId peer_id, double /*now*/) {
    const auto peer_it = peers_.find(peer_id);
    if (peer_it == peers_.end()) {
        return 0;
    }
    peer_it->second.established = false;
    std::size_t removed = 0;
    // A full scan: production routers keep a per-peer index (Adj-RIB-In) to
    // make this O(routes from the peer). See docs/ARCHITECTURE.md.
    for (auto it = entries_.begin(); it != entries_.end();) {
        auto& entry = it->second;
        const auto before = entry.routes.size();
        std::erase_if(entry.routes, [&](const Route& r) { return r.peer == peer_id; });
        if (entry.routes.size() != before) {
            ++removed;
            reselect(it->first, entry);
        }
        if (entry.routes.empty()) {
            it = entries_.erase(it);
        } else {
            ++it;
        }
    }
    peer_it->second.prefixes = 0;
    return removed;
}

std::size_t Rib::release_damped(double now) {
    std::size_t released = 0;
    for (const auto& key : damper_.collect_reusable(now)) {
        const auto it = entries_.find(key.prefix);
        if (it == entries_.end()) {
            continue;
        }
        for (auto& route : it->second.routes) {
            if (route.peer == key.peer && route.suppressed) {
                route.suppressed = false;
                ++released;
                reselect(key.prefix, it->second);
                break;
            }
        }
    }
    return released;
}

std::vector<FibChange> Rib::drain_changes() {
    std::vector<FibChange> out;
    out.reserve(pending_.size());
    for (const auto& [prefix, change] : pending_) {
        if (change.old_next_hop != change.new_next_hop) {
            out.push_back(change);
        }
    }
    pending_.clear();
    // Deterministic order (shortest first keeps DIR-24-8 writes minimal).
    std::sort(out.begin(), out.end(), [](const FibChange& a, const FibChange& b) {
        return a.prefix.length != b.prefix.length ? a.prefix.length < b.prefix.length
                                                  : a.prefix.network < b.prefix.network;
    });
    return out;
}

std::span<const Route> Rib::candidates(const Prefix& prefix) const noexcept {
    const auto it = entries_.find(prefix);
    if (it == entries_.end()) {
        return {};
    }
    return it->second.routes;
}

const Route* Rib::best(const Prefix& prefix) const noexcept {
    const auto it = entries_.find(prefix);
    if (it == entries_.end() || it->second.best_index < 0) {
        return nullptr;
    }
    return &it->second.routes[static_cast<std::size_t>(it->second.best_index)];
}

std::optional<DecisionStep> Rib::best_reason(const Prefix& prefix) const noexcept {
    const auto it = entries_.find(prefix);
    if (it == entries_.end() || it->second.best_index < 0) {
        return std::nullopt;
    }
    return it->second.reason;
}

NextHopIndex Rib::best_next_hop(const Prefix& prefix) const noexcept {
    const auto it = entries_.find(prefix);
    return it == entries_.end() ? kNoRoute : it->second.best_nh;
}

std::size_t Rib::path_count() const noexcept {
    std::size_t total = 0;
    for (const auto& [prefix, entry] : entries_) {
        total += entry.routes.size();
    }
    return total;
}

std::size_t Rib::peer_prefix_count(PeerId peer) const noexcept {
    const auto it = peers_.find(peer);
    return it == peers_.end() ? 0 : it->second.prefixes;
}

}  // namespace rte
