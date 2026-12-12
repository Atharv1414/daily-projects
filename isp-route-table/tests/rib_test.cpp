#include "rte/rib.hpp"

#include <gtest/gtest.h>

namespace rte {
namespace {

constexpr PeerId kTransitA = 1;
constexpr PeerId kTransitB = 2;
constexpr PeerId kCustomer = 3;
constexpr PeerId kReflector = 4;

Rib make_rib(DampingConfig damping = {}) {
    Rib rib({}, damping);
    rib.add_peer({kTransitA, "A", 64497, PeerType::Ebgp, Relationship::Transit,
                  make_addr(192, 0, 2, 1), 0, 10});
    rib.add_peer({kTransitB, "B", 64498, PeerType::Ebgp, Relationship::Transit,
                  make_addr(192, 0, 2, 9), 0, 10});
    rib.add_peer({kCustomer, "C", 64505, PeerType::Ebgp, Relationship::Customer,
                  make_addr(203, 0, 113, 5), 3, 1});
    rib.add_peer({kReflector, "RR", 64500, PeerType::Ibgp, Relationship::Internal,
                  make_addr(10, 255, 0, 1), 0, 3});
    return rib;
}

PathAttributes via(Asn first, std::vector<Asn> rest, Addr nh) {
    PathAttributes a;
    a.as_path.push_back(first);
    a.as_path.insert(a.as_path.end(), rest.begin(), rest.end());
    a.next_hop = nh;
    return a;
}

const Prefix kP = make_prefix(make_addr(81, 2, 64, 0), 20);
const Addr kNhA = make_addr(192, 0, 2, 2);
const Addr kNhB = make_addr(192, 0, 2, 10);
const Addr kNhC = make_addr(203, 0, 113, 6);

TEST(Rib, InstallsBestAndKeepsBackup) {
    auto rib = make_rib();
    EXPECT_EQ(rib.announce(kTransitA, kP, via(64497, {65540, 9}, kNhA), 0),
              UpdateOutcome::Installed);
    EXPECT_EQ(rib.announce(kTransitB, kP, via(64498, {65540, 65541, 9}, kNhB), 0),
              UpdateOutcome::Backup);
    EXPECT_EQ(rib.best(kP)->peer, kTransitA);
    EXPECT_EQ(rib.candidates(kP).size(), 2U);
    EXPECT_EQ(rib.best(kP)->attrs.local_pref, 100U);  // transit default applied
    const auto changes = rib.drain_changes();
    ASSERT_EQ(changes.size(), 1U);
    EXPECT_EQ(changes[0].old_next_hop, kNoRoute);
    EXPECT_EQ(rib.next_hops().address(changes[0].new_next_hop), kNhA);
}

TEST(Rib, CustomerRouteBeatsTransitEvenWithALongerPath) {
    auto rib = make_rib();
    (void)rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 0);
    EXPECT_EQ(rib.announce(kCustomer, kP, via(64505, {64505, 64505, 9}, kNhC), 0),
              UpdateOutcome::Installed);
    EXPECT_EQ(rib.best_reason(kP), DecisionStep::LocalPref);
}

TEST(Rib, WithdrawFallsBackToTheBackupAndThenToNothing) {
    auto rib = make_rib();
    (void)rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 0);
    (void)rib.announce(kTransitB, kP, via(64498, {65541, 9}, kNhB), 0);
    (void)rib.drain_changes();
    EXPECT_EQ(rib.withdraw(kTransitA, kP, 1), UpdateOutcome::Withdrawn);
    EXPECT_EQ(rib.best(kP)->peer, kTransitB);
    EXPECT_EQ(rib.withdraw(kTransitB, kP, 2), UpdateOutcome::Withdrawn);
    EXPECT_EQ(rib.best(kP), nullptr);
    EXPECT_EQ(rib.prefix_count(), 0U);
    EXPECT_EQ(rib.withdraw(kTransitB, kP, 3), UpdateOutcome::NotFound);
    const auto changes = rib.drain_changes();
    ASSERT_EQ(changes.size(), 1U);  // A -> B -> none coalesced into A -> none
    EXPECT_EQ(changes[0].new_next_hop, kNoRoute);
}

TEST(Rib, ChurnThatEndsWhereItStartedProducesNoFibChange) {
    auto rib = make_rib(DampingConfig{.enabled = false});
    (void)rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 0);
    (void)rib.announce(kTransitB, kP, via(64498, {65541, 9}, kNhB), 0);
    (void)rib.drain_changes();
    for (int i = 0; i < 5; ++i) {
        (void)rib.withdraw(kTransitA, kP, i);
        (void)rib.announce(kTransitA, kP, via(64497, {9}, kNhA), i + 0.5);
    }
    EXPECT_EQ(rib.stats().next_hop_changes, 1U + 10U);
    EXPECT_TRUE(rib.drain_changes().empty());
}

TEST(Rib, ImplicitWithdrawReplacesThePeersPreviousPath) {
    auto rib = make_rib();
    (void)rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 0);
    const auto other_nh = make_addr(192, 0, 2, 3);
    (void)rib.announce(kTransitA, kP, via(64497, {65540, 9}, other_nh), 1);
    EXPECT_EQ(rib.candidates(kP).size(), 1U);
    EXPECT_EQ(rib.best(kP)->attrs.next_hop, other_nh);
    EXPECT_EQ(rib.peer_prefix_count(kTransitA), 1U);
}

TEST(Rib, DuplicateAnnouncementIsANoOp) {
    auto rib = make_rib();
    (void)rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 0);
    (void)rib.drain_changes();
    const auto changes_before = rib.stats().best_path_changes;
    EXPECT_EQ(rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 1), UpdateOutcome::Installed);
    EXPECT_EQ(rib.stats().best_path_changes, changes_before);
    EXPECT_EQ(rib.pending_changes(), 0U);
}

TEST(Rib, RejectedUpdateRemovesThePeersEarlierRoute) {
    auto rib = make_rib();
    (void)rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 0);
    EXPECT_EQ(rib.announce(kTransitA, kP, via(64497, {64500, 9}, kNhA), 1),
              UpdateOutcome::Rejected);
    EXPECT_EQ(rib.last_reject(), RejectReason::AsLoop);
    EXPECT_EQ(rib.best(kP), nullptr);
    EXPECT_EQ(rib.stats().rejects[static_cast<std::size_t>(RejectReason::AsLoop)], 1U);
}

TEST(Rib, PeerDownWithdrawsEverythingAndBlocksUntilUp) {
    auto rib = make_rib();
    for (unsigned i = 0; i < 20; ++i) {
        const auto p = make_prefix(make_addr(81, 2, i, 0), 24);
        (void)rib.announce(kTransitA, p, via(64497, {9}, kNhA), 0);
        if (i % 2 == 0) {
            (void)rib.announce(kTransitB, p, via(64498, {9}, kNhB), 0);
        }
    }
    (void)rib.drain_changes();
    EXPECT_EQ(rib.peer_down(kTransitA, 10), 20U);
    EXPECT_EQ(rib.prefix_count(), 10U);
    EXPECT_EQ(rib.drain_changes().size(), 20U);  // 10 move to B, 10 disappear
    EXPECT_EQ(rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 11), UpdateOutcome::PeerDown);
    rib.peer_up(kTransitA);
    EXPECT_EQ(rib.announce(kTransitA, kP, via(64497, {9}, kNhA), 12), UpdateOutcome::Installed);
}

TEST(Rib, MaxPrefixLimitTearsTheSessionDown) {
    auto rib = make_rib();
    for (unsigned i = 0; i < 3; ++i) {
        EXPECT_EQ(rib.announce(kCustomer, make_prefix(make_addr(81, 2, i, 0), 24),
                               via(64505, {}, kNhC), 0),
                  UpdateOutcome::Installed);
    }
    EXPECT_EQ(
        rib.announce(kCustomer, make_prefix(make_addr(81, 2, 9, 0), 24), via(64505, {}, kNhC), 1),
        UpdateOutcome::MaxPrefix);
    EXPECT_FALSE(rib.peer_established(kCustomer));
    EXPECT_EQ(rib.prefix_count(), 0U);
}

TEST(Rib, FlappingRouteIsSuppressedThenReleased) {
    auto rib = make_rib();
    (void)rib.announce(kTransitB, kP, via(64498, {9}, kNhB), 0);
    (void)rib.announce(kTransitA, kP, via(64497, {65540, 65541, 9}, kNhA), 0);
    EXPECT_EQ(rib.best(kP)->peer, kTransitB);
    for (int i = 1; i <= 3; ++i) {
        (void)rib.withdraw(kTransitB, kP, i * 30.0);
        (void)rib.announce(kTransitB, kP, via(64498, {9}, kNhB), i * 30.0 + 5);
    }
    EXPECT_EQ(rib.best(kP)->peer, kTransitA) << "B's route should be damped";
    EXPECT_TRUE(rib.candidates(kP)[0].suppressed || rib.candidates(kP)[1].suppressed);
    EXPECT_EQ(rib.release_damped(200.0), 0U);
    EXPECT_EQ(rib.release_damped(3000.0), 1U);
    EXPECT_EQ(rib.best(kP)->peer, kTransitB);
}

TEST(Rib, IbgpRoutesAreNotDamped) {
    auto rib = make_rib();
    const auto p = make_prefix(make_addr(91, 210, 3, 64), 27);
    PathAttributes a;
    a.next_hop = make_addr(10, 20, 0, 1);
    for (int i = 0; i < 6; ++i) {
        (void)rib.announce(kReflector, p, a, i);
        (void)rib.withdraw(kReflector, p, i + 0.5);
    }
    EXPECT_EQ(rib.announce(kReflector, p, a, 10), UpdateOutcome::Installed);
    EXPECT_EQ(rib.damper().tracked(), 0U);
}

TEST(Rib, UnknownPeerIsCounted) {
    auto rib = make_rib();
    EXPECT_EQ(rib.announce(99, kP, via(1, {}, kNhA), 0), UpdateOutcome::UnknownPeer);
    EXPECT_EQ(rib.withdraw(99, kP, 0), UpdateOutcome::UnknownPeer);
    EXPECT_EQ(rib.stats().outcomes[static_cast<std::size_t>(UpdateOutcome::UnknownPeer)], 2U);
}

}  // namespace
}  // namespace rte
