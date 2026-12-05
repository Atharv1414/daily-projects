# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Input
        GEN[generator.cpp<br/>seeded GB timetable]
        FEED[gtfs.cpp<br/>feed reader / writer]
    end
    subgraph Model
        NET[network.cpp<br/>validate + build indexes]
        DIS[disruption.cpp<br/>copy-on-write changes]
    end
    subgraph Algorithms
        CSA[csa.cpp]
        RAP[raptor.cpp]
        PRO[profile.cpp]
        REF[reference.cpp<br/>test oracle]
    end
    subgraph Service
        PLN[planner.cpp<br/>snapshot + jthread pool]
        CLI[apps/main.cpp]
        BEN[bench/bench_main.cpp]
    end
    GEN --> NET
    FEED --> NET
    NET --> DIS --> NET
    NET --> CSA & RAP & REF
    CSA --> PRO
    CSA & RAP --> PLN --> CLI
    PLN --> BEN
```

`Network` is immutable once built. Every algorithm takes a `const Network&` and keeps its own scratch buffers, so a network can be shared by any number of threads and an algorithm object is reused across queries by one thread.

## The transfer model (shared by every algorithm)

Getting this exactly the same in three implementations is most of the work, so it is written down once:

| Situation | Rule |
|---|---|
| Staying on the same train | no change time |
| Train to train at one station | `departure >= arrival + station.min_change` |
| Starting at the origin | may board anything leaving at or after the query time |
| Walk (footpath) | only directly after a train, or from the origin; its duration already includes getting to the platform |
| Walk then train | may board as soon as the walk ends |
| Walk to the destination | allowed; counts as arriving |
| Two walks in a row | not allowed |

Each station therefore carries two labels: `arr` (reached by train, or the origin) and `foot` (reached by a walk). The time from which a train can be boarded is `ready = min(arr + min_change, foot)`, with no change time at the origin. `check_journey` enforces the same table independently of the algorithms.

## Key decisions and trade-offs

**Two algorithms, not one.** CSA is simpler and the fastest way to answer "earliest arrival" (about 10 µs here); RAPTOR answers the more useful question "what are my options with fewer changes?" in one run. Real planners keep both: CSA for profile/departure-board work, RAPTOR for user-facing options. *Rejected:* Dijkstra on a time-expanded graph. It is correct, but it needs a node per event and a priority queue, and is typically several times slower than either of these on timetable data.

**Routes are split for FIFO.** RAPTOR's binary search for "earliest catchable trip" assumes trips on a route never overtake each other. Rather than assume the input obeys this, `Network::build` groups trips by calling pattern and greedily splits a group whenever a trip would overtake the last trip of every existing route. *Cost:* slightly more routes to scan when patterns overtake; *benefit:* correctness never depends on the feed being tidy. A test builds an overtaking case on purpose.

**Pruning in RAPTOR.** Local pruning (a label must beat the best label at that station from any round) and target pruning (it must beat the best arrival at the destination) cut work by roughly 3 to 8x against the unpruned oracle, and still give the exact Pareto set because each round's labels are kept separately for reconstruction (inherited labels are marked and skipped while walking back).

**A simple oracle instead of trusting the clever code.** `reference_arrivals` relaxes every call of every trip each round, with no routes, pruning or early exit. It is slow (60 to 170 µs) and obviously right, which is the point: the differential tests compare CSA's arrival and RAPTOR's whole Pareto front with it on 300 random queries.

**Snapshot isolation for disruptions.** Disruptions never edit a network in place; they copy the trips, apply changes and build a new `Network`, which `JourneyPlanner::publish` swaps in. Queries hold a `shared_ptr` to the snapshot they started on, so they see a consistent timetable. *Trade-off:* a rebuild costs a few milliseconds for this network, fine for disruption rates (a few a minute) but not for second-by-second train positions; a real-time feed would patch delays into a delta layer instead. *Rejected:* `std::atomic<std::shared_ptr>`, which libc++ on Apple toolchains does not yet provide; a mutex around a pointer copy is uncontended in practice.

**Delays recover from dwell time.** A delayed train makes up time at later calls by shortening dwell (never leaving before it arrives). This keeps the times strictly increasing, so the delayed network still validates.

**Work distribution.** Batch queries are handed out in chunks of 16 from an atomic counter, which balances uneven query costs without a queue or locks. Each worker owns a CSA and a RAPTOR object, so there is no sharing of scratch memory.

**Portable determinism.** The generator uses `std::mt19937_64` (fully specified by the standard) and its own modulo mapping, because `std::uniform_int_distribution` produces different numbers on libstdc++ and libc++ and would make "same seed, same timetable" false between CI and a Mac.

## Complexity

| Operation | Cost |
|---|---|
| Build | O(C log C) for C connections, plus O(T · S) to group T trips of S calls into routes |
| CSA query | O(C') where C' is the connections between the query time and the best arrival |
| RAPTOR query | O(K · (R' · S + F)) for K rounds, R' marked routes, F footpaths |
| Profile search | one CSA per departure opportunity in the window |
| Reference oracle | O(K · T · S), no pruning |

## Known limitations and next steps

- One service day only, with no calendars (`calendar.txt`) or overnight wrap-around; a real feed would need service-day expansion.
- No fares, reservations, platform numbers or pick-up/set-down-only calls.
- Footpaths must be listed explicitly; there is no geographic walking search.
- Profile search reruns CSA per departure; a proper rRAPTOR or profile CSA would share work between departures.
- Multi-criteria beyond two (for example walking time or reliability) would need McRAPTOR with label bags.
- Delays rebuild the whole network; a delta overlay would make real-time updates cheaper.
