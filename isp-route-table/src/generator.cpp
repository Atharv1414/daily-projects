#include "rte/generator.hpp"

#include <algorithm>
#include <array>
#include <map>
#include <unordered_set>

#include "rte/policy.hpp"

namespace rte {

namespace {

// Portable helpers: std::uniform_*_distribution differ between libstdc++ and
// libc++, and the scenario must be identical on Linux CI and macOS.
std::uint64_t below(std::mt19937_64& rng, std::uint64_t n) { return rng() % n; }
double unit(std::mt19937_64& rng) {
    return static_cast<double>(rng() >> 11) * (1.0 / 9007199254740992.0);
}
bool chance(std::mt19937_64& rng, double p) { return unit(rng) < p; }

constexpr Asn kLocalAs = 64500;
constexpr Asn kTransitAAs = 64497;
constexpr Asn kTransitBAs = 64498;
constexpr Asn kRouteServerAs = 64499;
constexpr Asn kPrivatePeerAs = 64501;
constexpr Asn kSchoolsAs = 64505;
constexpr Asn kHostingAs = 64506;

constexpr std::array<Asn, 16> kBackboneAs = {65536, 65537, 65538, 65539, 65540, 65541,
                                             65542, 65543, 65544, 65545, 65546, 65547,
                                             65548, 65549, 65550, 65551};

std::vector<Asn> random_tail(std::mt19937_64& rng, Asn origin, std::size_t min_mid,
                             std::size_t max_mid) {
    std::vector<Asn> tail;
    const auto mid = min_mid + below(rng, max_mid - min_mid + 1);
    for (std::size_t i = 0; i < mid; ++i) {
        tail.push_back(kBackboneAs[below(rng, kBackboneAs.size())]);
    }
    // Occasional prepending by the origin to de-prefer a path.
    const auto prepends = chance(rng, 0.08) ? 1 + below(rng, 3) : 0;
    for (std::uint64_t i = 0; i <= prepends; ++i) {
        tail.push_back(origin);
    }
    return tail;
}

PathAttributes path_via(Asn first, std::vector<Asn> tail, Addr next_hop, std::uint32_t med,
                        Origin origin) {
    PathAttributes a;
    a.next_hop = next_hop;
    a.as_path.push_back(first);
    a.as_path.insert(a.as_path.end(), tail.begin(), tail.end());
    a.med = med;
    a.origin = origin;
    return a;
}

Event announce(double t, PeerId peer, const Prefix& p, PathAttributes attrs) {
    Event e;
    e.time = t;
    e.kind = Event::Kind::Announce;
    e.peer = peer;
    e.prefix = p;
    e.attrs = std::move(attrs);
    return e;
}

Event withdraw(double t, PeerId peer, const Prefix& p) {
    Event e;
    e.time = t;
    e.kind = Event::Kind::Withdraw;
    e.peer = peer;
    e.prefix = p;
    return e;
}

Prefix random_prefix(std::mt19937_64& rng, const std::vector<Prefix>& existing) {
    while (true) {
        // A quarter of real-table prefixes are more-specifics of another
        // announced prefix (traffic engineering, de-aggregation).
        if (!existing.empty() && chance(rng, 0.25)) {
            const auto& parent = existing[below(rng, existing.size())];
            if (parent.length < 24) {
                const auto len =
                    parent.length + 1 +
                    static_cast<int>(below(rng, static_cast<std::uint64_t>(24 - parent.length)));
                const auto span = parent.last() - parent.first() + 1ULL;
                const auto addr = static_cast<Addr>(parent.first() + below(rng, span));
                const auto p = make_prefix(addr, len);
                if (!is_martian(p)) {
                    return p;
                }
            }
            continue;
        }
        const int len = sample_prefix_length(rng);
        const auto first_octet = static_cast<Addr>(1 + below(rng, 223));
        const auto addr = (first_octet << 24) | static_cast<Addr>(below(rng, 1ULL << 24));
        const auto p = make_prefix(addr, len);
        if (!is_martian(p)) {
            return p;
        }
    }
}

struct Holder {
    PeerId peer;
    Asn first_as;
    std::vector<Addr> next_hops;
};

}  // namespace

int sample_prefix_length(std::mt19937_64& rng) {
    // Weights per length 8..24, from the shape of a public IPv4 table (2025).
    static constexpr std::array<int, 17> kWeights = {1,  1,   3,   8,   15,  30,   55,  100, 130,
                                                     90, 150, 280, 420, 390, 1100, 700, 6000};
    static constexpr int kTotal = [] {
        int t = 0;
        for (const int w : kWeights) {
            t += w;
        }
        return t;
    }();
    auto pick = static_cast<int>(below(rng, kTotal));
    for (std::size_t i = 0; i < kWeights.size(); ++i) {
        pick -= kWeights[i];
        if (pick < 0) {
            return 8 + static_cast<int>(i);
        }
    }
    return 24;
}

Scenario generate_scenario(const ScenarioConfig& config) {
    std::mt19937_64 rng(config.seed);
    Scenario s;
    const auto nh = [](unsigned a, unsigned b, unsigned c, unsigned d) {
        return make_addr(a, b, c, d);
    };
    s.peers = {
        {peers::kTransitA, "Northgate Transit", kTransitAAs, PeerType::Ebgp, Relationship::Transit,
         nh(192, 0, 2, 1), 0, 10},
        {peers::kTransitB, "Meridian Carrier", kTransitBAs, PeerType::Ebgp, Relationship::Transit,
         nh(192, 0, 2, 9), 0, 10},
        {peers::kRouteServer, "Thames Exchange route server", kRouteServerAs, PeerType::Ebgp,
         Relationship::Peering, nh(198, 51, 100, 1), 0, 5},
        {peers::kPrivatePeer, "Quayside Hosting (PNI)", kPrivatePeerAs, PeerType::Ebgp,
         Relationship::Peering, nh(192, 0, 2, 17), 0, 5},
        {peers::kCustomerSchools, "Brindle Schools Network", kSchoolsAs, PeerType::Ebgp,
         Relationship::Customer, nh(203, 0, 113, 5), 40, 1},
        {peers::kCustomerHosting, "Harbour Data Centres", kHostingAs, PeerType::Ebgp,
         Relationship::Customer, nh(203, 0, 113, 6), 200, 1},
        {peers::kReflector, "rr1.man (route reflector)", kLocalAs, PeerType::Ibgp,
         Relationship::Internal, nh(10, 255, 0, 1), 0, 3},
    };
    const std::vector<Holder> transit_like = {
        {peers::kTransitA, kTransitAAs, {nh(192, 0, 2, 2), nh(192, 0, 2, 3)}},
        {peers::kTransitB, kTransitBAs, {nh(192, 0, 2, 10)}},
        {peers::kRouteServer, kRouteServerAs, {}},
        {peers::kPrivatePeer, kPrivatePeerAs, {nh(192, 0, 2, 18)}},
    };
    std::vector<Addr> ix_members;
    for (unsigned i = 10; i < 50; ++i) {
        ix_members.push_back(nh(198, 51, 100, i));
    }

    // Globally routed prefixes, unique.
    std::unordered_set<Prefix, PrefixHash> seen;
    s.origin_prefixes.reserve(config.prefixes);
    while (s.origin_prefixes.size() < config.prefixes) {
        const auto p = random_prefix(rng, s.origin_prefixes);
        if (seen.insert(p).second) {
            s.origin_prefixes.push_back(p);
        }
    }
    std::vector<Asn> origin_of(s.origin_prefixes.size());
    for (auto& o : origin_of) {
        o = 4'200'000'000U + static_cast<Asn>(below(rng, 70'000));
    }

    // Live state: what each peer currently announces (ordered for determinism).
    std::map<std::pair<PeerId, Prefix>, PathAttributes> live;
    const auto send = [&](std::vector<Event>& out, double t, PeerId peer, const Prefix& p,
                          PathAttributes a) {
        live[{peer, p}] = a;
        out.push_back(announce(t, peer, p, std::move(a)));
    };
    const auto transit_path = [&](const Holder& h, std::size_t i) {
        const auto origin = origin_of[i];
        const bool exchange = h.peer == peers::kRouteServer || h.peer == peers::kPrivatePeer;
        auto tail = exchange ? random_tail(rng, origin, 0, 1) : random_tail(rng, origin, 1, 4);
        const Addr hop = h.next_hops.empty() ? ix_members[below(rng, ix_members.size())]
                                             : h.next_hops[below(rng, h.next_hops.size())];
        const std::uint32_t med =
            h.peer == peers::kTransitB ? static_cast<std::uint32_t>(below(rng, 3) * 10) : 0;
        const Origin org = chance(rng, 0.04) ? Origin::Incomplete : Origin::Igp;
        return path_via(h.first_as, std::move(tail), hop, med, org);
    };
    static constexpr std::array<double, 4> kVisibility = {1.0, 0.93, 0.28, 0.06};

    for (std::size_t i = 0; i < s.origin_prefixes.size(); ++i) {
        for (std::size_t h = 0; h < transit_like.size(); ++h) {
            if (chance(rng, kVisibility[h])) {
                send(s.initial, 0.0, transit_like[h].peer, s.origin_prefixes[i],
                     transit_path(transit_like[h], i));
            }
        }
    }
    // Customers: their own address space, also visible through transit A
    // (multihomed) so local-pref has something to decide.
    const std::array<std::pair<Prefix, std::size_t>, 2> customer_blocks = {
        std::pair{make_prefix(make_addr(81, 2, 64, 0), 20), std::size_t{12}},
        std::pair{make_prefix(make_addr(91, 210, 0, 0), 16), std::size_t{60}},
    };
    std::vector<Prefix> hosting_prefixes;
    for (std::size_t c = 0; c < customer_blocks.size(); ++c) {
        const auto [block, count] = customer_blocks[c];
        const PeerId peer = c == 0 ? peers::kCustomerSchools : peers::kCustomerHosting;
        const Asn as = c == 0 ? kSchoolsAs : kHostingAs;
        const Addr hop = c == 0 ? nh(203, 0, 113, 5) : nh(203, 0, 113, 6);
        for (std::size_t k = 0; k < count; ++k) {
            const auto p = make_prefix(block.network + static_cast<Addr>(k << 8), 24);
            send(s.initial, 0.0, peer, p, path_via(as, {}, hop, 0, Origin::Igp));
            if (chance(rng, 0.5)) {
                send(s.initial, 0.0, peers::kTransitA, p,
                     path_via(kTransitAAs, {65540, as}, nh(192, 0, 2, 2), 0, Origin::Igp));
            }
            if (c == 1) {
                hosting_prefixes.push_back(p);
            }
        }
    }
    // iBGP: customer more-specifics learnt by other PoPs (/25-/28).
    for (std::size_t k = 0; k < 300; ++k) {
        const auto& parent = hosting_prefixes[below(rng, hosting_prefixes.size())];
        const int len = 25 + static_cast<int>(below(rng, 4));
        const auto addr = parent.network + static_cast<Addr>(below(rng, 256));
        PathAttributes a;
        a.next_hop = nh(10, 20, 0, static_cast<unsigned>(1 + below(rng, 8)));
        a.local_pref = 100;
        send(s.initial, 0.0, peers::kReflector, make_prefix(addr, len), a);
    }
    const auto initial_live = live;

    // Churn.
    std::vector<std::pair<PeerId, Prefix>> keys;
    keys.reserve(live.size());
    for (const auto& kv : live) {
        if (kv.first.first <= peers::kPrivatePeer) {
            keys.push_back(kv.first);
        }
    }
    std::vector<Event> churn;
    std::vector<Event> later;  // re-announcements after a withdraw
    double t = 0.0;
    const double step = config.duration_seconds / static_cast<double>(config.updates + 1);
    for (std::size_t u = 0; u < config.updates; ++u) {
        t += step * (0.5 + unit(rng));
        const double roll = unit(rng);
        if (roll < config.noise_rate) {
            // Bad announcements: martian, too specific, AS loop, wrong first AS.
            const auto kind = below(rng, 4);
            const Holder& h = transit_like[below(rng, 2)];
            Prefix p = make_prefix(make_addr(10, static_cast<unsigned>(below(rng, 256)), 0, 0), 16);
            auto a =
                path_via(h.first_as, {65541, 4'200'000'001U}, h.next_hops.front(), 0, Origin::Igp);
            if (kind == 1) {
                p = make_prefix(
                    s.origin_prefixes[below(rng, s.origin_prefixes.size())].network | 0x80U, 25);
            } else if (kind == 2) {
                p = s.origin_prefixes[below(rng, s.origin_prefixes.size())];
                a.as_path.insert(a.as_path.begin() + 1, kLocalAs);
            } else if (kind == 3) {
                p = s.origin_prefixes[below(rng, s.origin_prefixes.size())];
                a.as_path.front() = 65545;
            }
            churn.push_back(announce(t, h.peer, p, a));
            continue;
        }
        if (roll < 0.06) {
            const auto i = below(rng, s.origin_prefixes.size());
            auto p = random_prefix(rng, s.origin_prefixes);
            if (!seen.insert(p).second) {
                continue;
            }
            send(churn, t, peers::kTransitA, p, transit_path(transit_like[0], i));
            continue;
        }
        const auto& key = keys[below(rng, keys.size())];
        const auto it = live.find(key);
        if (it == live.end()) {
            continue;
        }
        const auto holder = static_cast<std::size_t>(key.first - 1);
        const auto origin_index = below(rng, s.origin_prefixes.size());
        if (roll < 0.26) {
            churn.push_back(withdraw(t, key.first, key.second));
            auto back = transit_path(transit_like[holder], origin_index);
            back.as_path.back() = it->second.as_path.back();
            later.push_back(announce(t + 30.0 + unit(rng) * 870.0, key.first, key.second, back));
            live.erase(it);
            continue;
        }
        if (roll < 0.40) {
            // Path exploration: a remote failure makes the peer briefly send a
            // longer, prepended path, then the original once it reconverges.
            const auto original = it->second;
            auto detour = original;
            detour.as_path.insert(detour.as_path.begin() + 1, 2, kBackboneAs[below(rng, 16)]);
            detour.next_hop = transit_like[holder].next_hops.empty()
                                  ? ix_members[below(rng, ix_members.size())]
                                  : transit_like[holder].next_hops.back();
            send(churn, t, key.first, key.second, std::move(detour));
            send(churn, t + 0.005 + unit(rng) * 0.035, key.first, key.second, original);
            continue;
        }
        auto changed = transit_path(transit_like[holder], origin_index);
        changed.as_path.back() = it->second.as_path.back();  // same origin AS
        send(churn, t, key.first, key.second, std::move(changed));
    }
    // Flapping prefixes on transit B (a faulty link in their network).
    std::vector<Prefix> flappers;
    for (const auto& [key, attrs] : initial_live) {
        if (key.first == peers::kTransitB && flappers.size() < config.flapping_prefixes &&
            chance(rng, 0.01)) {
            flappers.push_back(key.second);
        }
    }
    for (const auto& p : flappers) {
        const auto& original = initial_live.at({peers::kTransitB, p});
        double ft = 1'000.0 + unit(rng) * 300.0;
        while (ft < 2'200.0) {
            churn.push_back(withdraw(ft, peers::kTransitB, p));
            churn.push_back(announce(ft + 10.0 + unit(rng) * 20.0, peers::kTransitB, p, original));
            ft += 60.0 + unit(rng) * 90.0;
        }
    }
    // Session reset on transit B, followed by a full table resend.
    if (config.peer_reset_at >= 0.0) {
        Event down;
        down.time = config.peer_reset_at;
        down.kind = Event::Kind::PeerDown;
        down.peer = peers::kTransitB;
        churn.push_back(down);
        Event up = down;
        up.time = config.peer_reset_at + 45.0;
        up.kind = Event::Kind::PeerUp;
        churn.push_back(up);
        std::size_t n = 0;
        for (const auto& [key, attrs] : initial_live) {
            if (key.first == peers::kTransitB) {
                const double at = up.time + 0.5 + static_cast<double>(n++) * 0.0002;
                churn.push_back(announce(at, peers::kTransitB, key.second, attrs));
            }
        }
    }
    churn.insert(churn.end(), later.begin(), later.end());
    std::stable_sort(churn.begin(), churn.end(),
                     [](const Event& a, const Event& b) { return a.time < b.time; });
    s.updates = std::move(churn);
    return s;
}

}  // namespace rte
