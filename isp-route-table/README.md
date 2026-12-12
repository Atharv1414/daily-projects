# 🌐 ISP Routing Table and Forwarding Engine

The control plane and forwarding table of an internet edge router, written from scratch in C++20. It is built for Fenwire Broadband, an invented UK ISP (AS64500) that buys transit from two carriers, peers at an exchange, and sells connectivity to a schools network and a hosting company. The engine takes BGP-style announcements from seven neighbours, filters them, picks a best path per prefix with the RFC 4271 decision process, damps flapping routes, and turns the result into a forwarding table that packet threads can read at hundreds of millions of lookups per second while it is being updated. It has three lookup structures (a binary trie, DIR-24-8 and Poptrie), and differential tests prove all three give the same answer for every address.

## 🏛 Architecture

```mermaid
flowchart LR
    F[Update feed<br/>table dumps + churn] --> P[Parser<br/>bad lines reported]
    P --> I{Import policy<br/>martians, /25+, AS loops,<br/>first AS, max-prefix}
    I --> D[Flap damping<br/>RFC 2439 penalties]
    D --> R[(Loc-RIB<br/>every path per prefix)]
    R --> B[Best path<br/>deterministic MED]
    B --> C[Change buffer<br/>coalesced per batch]
    C -->|every 50 ms| W[FIB writer]
    W --> T[(Binary trie<br/>authoritative)]
    W --> L[DIR-24-8 copy A]
    W --> M[DIR-24-8 copy B]
    L & M -. left-right publish .-> Q[Packet threads<br/>lock-free lookups]
    T --> PT[Poptrie<br/>5 MiB rebuild]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest (parameterised + differential tests), AddressSanitizer + UBSan, clang-format, `std::jthread`, `std::span`, `std::popcount`, left-right concurrency

## 🧩 The problem

An edge router hears about 200,000 destinations from several neighbours, often several paths to each, and the picture changes all the time. It has to answer three questions correctly and quickly:

1. **Which path should we use?** The commercial answer is "a customer's route if we have one (they pay us), then a free peer, then transit (we pay)". After that come the RFC 4271 tie-breakers. MED is a known trap: it is only comparable between routes from the same neighbouring AS, so naive pairwise selection is not transitive and can pick different winners depending on the order updates arrive in.
2. **What should we refuse?** Private address space, prefixes longer than /24 from the internet, paths containing our own AS, routes from a customer who suddenly announces far more than agreed (a route leak), and routes that flap every minute.
3. **How do we change the forwarding table without breaking forwarding?** Packet threads cannot wait for a lock, must never see a half-applied update, and the table is too big (64 MB for DIR-24-8) to copy on every change.

## ✨ Features

- **IPv4 parsing that refuses ambiguity:** no leading zeros (often read as octal), no host bits in prefixes, and errors that say exactly what is wrong.
- **Import policy:** 13 martian blocks (including aggregates that cover them), a /24 limit for eBGP, AS-loop and first-AS checks, a path-length limit, a default route accepted from transit only, and per-peer max-prefix limits that tear the session down. A rejected update also removes the peer's earlier route for that prefix ("treat as withdraw").
- **Business-aware local preference** (Gao-Rexford): customer 200, peer 150, transit 100.
- **Best-path selection:** local-pref, AS-path length, origin, MED (same neighbour AS only), eBGP over iBGP, IGP cost, router id, peer id. It uses **deterministic MED** grouping, so the winner does not depend on arrival order (a test shows the naive procedure giving different winners for the same three routes). Every installed route records *which step* decided it.
- **Route-flap damping (RFC 2439):** exponential decay with a 15-minute half-life, suppress and reuse thresholds, a penalty ceiling so suppression always ends, and eBGP only.
- **Loc-RIB with change coalescing:** implicit withdraws, duplicate suppression, peer down/up, and a per-prefix change buffer, so a route that flaps within one batch costs the FIB nothing.
- **Three longest-prefix-match structures:**
  - *Binary trie:* exact and simple, and the authoritative copy.
  - *DIR-24-8* with **incremental updates:** each entry remembers the length of the prefix that wrote it, so an insert overwrites only shorter-prefix entries and a delete hands its entries back to the covering route. Second-level groups for /25-/32 are allocated on demand and collapsed when no longer needed.
  - *Poptrie:* 6-bit stride, popcount-indexed children, compressed leaf runs and a 2^16 direct table, all in 5.4 MiB.
- **Left-right FIB:** two DIR-24-8 copies. Readers hold a reference-counted view and never lock during lookups. The writer updates the spare copy, publishes it, waits for old readers to drain, then replays the batch onto the other copy.
- **Feed format and generator:** a `bgpdump -m`-style text feed, and a deterministic scenario with a realistic prefix-length mix, de-aggregated more-specifics, MEDs, prepending, path-exploration bursts, 300 flapping prefixes, a transit session reset with full table resend, and 1% bad announcements.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/rte simulate                  # load, replay churn with 4 reader threads, verify
./build/release/rte bench                     # trie vs DIR-24-8 vs Poptrie
./build/release/rte show 81.2.64.9 8.8.8.8    # longest match with every candidate path
./build/release/rte gen --out feed.txt && ./build/release/rte replay feed.txt
```

Or use `make simulate`, `make bench`, `make show`, `make test`.

## 📟 Example output

All numbers below come from running the commands shown, as a release build on an Apple M2 laptop.

### `rte simulate` (200,000 prefixes, 386,759 churn events)

```text
[initial load] 0.22 s: 200,337 prefixes, 453,593 paths, 54 next hops, FIB 200,337 routes

[churn replay] 386,759 events in 2.59 s wall (149,236 events/s), batch interval 50 ms
  outcomes: installed=462,649 backup=340,790 withdrawn=31,967 rejected=1,513 suppressed=2,910 peer-down=436 not-found=119
  rejected by policy: martian=376 too-specific=418 as-loop=340 first-as-mismatch=379
  next-hop changes in the RIB 179,672 -> FIB changes after coalescing 171,724 (4.4% saved)
  FIB batches 63,303, largest 49,794 changes, DIR-24-8 words written 11,963,846
  batch apply time (both copies + reader drain): p50 5.8 us, p99 86.2 us, max 13399.2 us
  flap damping: 305 routes released after decay, 1 still suppressed
  4 reader threads did 2,648,409,344 lookups during the replay; next hops out of range: 0
  best path decided by (final table, 207,802 prefixes):
    local-pref         60,812   29.3%
    as-path-length     98,702   47.5%
    origin              2,322    1.1%
    router-id          28,263   13.6%
    only-candidate     17,703    8.5%

[verify] incremental FIB vs full rebuild on 1,000,000 random addresses: 0 mismatches; copies identical: yes
```

Timings vary by a few microseconds between runs. The 13 ms worst batch is the transit session reset: 49,794 prefixes move to the other carrier in one batch. A typical batch takes 6 µs.

### Batch interval trade-off (same scenario, `--batch-ms`)

| Batch interval | FIB batches | FIB changes | Saved by coalescing | p50 batch | p99 batch |
|---:|---:|---:|---:|---:|---:|
| 10 ms | 81,066 | 179,072 | 0.3% | 4.8 µs | 86.8 µs |
| 50 ms | 63,303 | 171,724 | 4.4% | 3.7 µs | 87.5 µs |
| 250 ms | 27,451 | 166,534 | 7.3% | 5.1 µs | 90.6 µs |
| 1,000 ms | 7,654 | 165,535 | 7.9% | 9.1 µs | 122.2 µs |

Longer batches absorb the path-exploration bursts (a route that briefly detours and comes back), but every extra millisecond is a millisecond of forwarding on the stale path. Most of the benefit arrives by 250 ms.

### `rte bench`

| Structure | Build | Memory | Random addresses | Traffic-like addresses |
|---|---:|---:|---:|---:|
| binary trie | 33 ms | 24.0 MiB | 99.1 ns (10 M/s) | 100.7 ns (10 M/s) |
| DIR-24-8 | 43 ms | 64.1 MiB | 4.2 ns (237 M/s) | 2.0 ns (501 M/s) |
| Poptrie | 51 ms | 5.4 MiB | 4.0 ns (249 M/s) | 6.7 ns (149 M/s) |

```text
Disagreements between the three on 2,000,000 addresses: 0
Updates: 171,724 FIB changes in 63,303 batches; incremental DIR-24-8 batch p50 0.7 us, p99 17.5 us; a full Poptrie rebuild takes 53 ms
Parallel lookups on one published DIR-24-8 copy (traffic-like addresses):
  1 thread : 259 M lookups/s
  2 threads: 801 M lookups/s
  4 threads: 1408 M lookups/s
  8 threads: 1522 M lookups/s
```

What the numbers say: DIR-24-8 is the fastest on real traffic (one memory read unless the destination sits under a /25 or longer route) and updates in under a microsecond, but costs 12 times the memory of Poptrie. Poptrie wins on random addresses, which fall into sparse space it answers from its direct table, but loses on traffic that walks deeper nodes, and it has to be rebuilt (53 ms) rather than patched. That is why the live FIB uses DIR-24-8 and Poptrie is kept as the compact option.

### `rte show` (why a route won)

```text
81.2.64.9 -> 81.2.64.0/24 via 203.0.113.5
  *> Brindle Schools Network        nh 203.0.113.5    lp 200 med   0 i path [64505 customer]
     Northgate Transit              nh 192.0.2.2      lp 100 med   0 i path [64497 65540 64505 transit]
  best path chosen by: local-pref
8.8.8.8 -> 8.8.0.0/16 via 192.0.2.10
     Northgate Transit              nh 192.0.2.3      lp 100 med   0 i path [64497 65546 4200059816 4200059816 4200059816 4200059816 transit]
  *> Meridian Carrier               nh 192.0.2.10     lp 100 med  20 i path [64498 65551 4200059816 transit]
  best path chosen by: as-path-length
10.1.1.1: no route (dropped)
```

The schools' own route beats transit even though it is the same destination: they are a paying customer. For 8.8.0.0/16 (a synthetic route, not the real one), the origin's prepending on one carrier pushes traffic to the other.

### `rte replay` (a bad line does not stop the feed)

```text
parsed 840,388 lines in 0.52 s: 840,386 events, 1 skipped, 1 errors
  line 840388: prefix has host bits set: '81.2.0.1/16'
```

## 🏗 Project structure

```
isp-route-table/
├── include/rte/
│   ├── ipv4.hpp          addresses, prefixes, strict parsing
│   ├── route.hpp         peers, path attributes, relationships
│   ├── best_path.hpp     RFC 4271 decision process, deterministic MED
│   ├── policy.hpp        import filters, martians
│   ├── damping.hpp       RFC 2439 route-flap damping
│   ├── rib.hpp           Loc-RIB, next-hop table, change coalescing
│   ├── binary_trie.hpp   authoritative trie + linear oracle for tests
│   ├── dir24_8.hpp       DIR-24-8 with incremental insert/delete
│   ├── poptrie.hpp       Poptrie (popcount multibit trie)
│   ├── fib.hpp           left-right published forwarding table
│   ├── router.hpp        control plane: replay, batching, damping scans
│   ├── update_stream.hpp feed format parser/writer
│   └── generator.hpp     deterministic Fenwire scenario
├── src/                  implementations
├── apps/main.cpp         `rte` CLI: simulate, show, bench, gen, replay
├── tests/                90 GoogleTest cases
├── docs/ARCHITECTURE.md
├── CMakeLists.txt, CMakePresets.json, Makefile
```

## 🎯 Skills demonstrated

- **Data structures under real constraints:** three longest-prefix-match designs measured on speed, memory, build and update cost, with a written argument for which one goes live.
- **Correctness by construction and by test:** a linear-scan oracle, differential tests across all structures on table edges (first and last address of every prefix, plus the addresses just outside), and incremental-versus-rebuild equivalence checks.
- **Concurrency without locks on the hot path:** the left-right pattern with reference-counted views, tested so that readers never see a torn batch and a held view keeps its version.
- **Protocol knowledge turned into code:** the BGP decision process, MED non-transitivity and its fix, flap damping, max-prefix and treat-as-withdraw handling.
- **Operational thinking:** batching that trades convergence time against write volume, with the numbers; feed errors that are reported rather than fatal; per-step decision statistics for debugging.
- **Modern, warning-clean C++20:** RAII and value types, `std::span`, `std::popcount`, `[[nodiscard]]`, a `Result` type, `-Wconversion -Wsign-conversion -Werror`, ASan and UBSan in the test build, and clang-format enforced in CI.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev   # Debug + ASan/UBSan
/tmp/daily-projects-venv/bin/clang-format --dry-run --Werror $(find include src apps tests -name '*.[ch]pp')
```

90 tests cover parsing, every decision step, MED order independence, martians and other policy rules, damping decay and caps, RIB coalescing, peer resets and max-prefix, the trie, DIR-24-8 group allocation and collapse, Poptrie edge cases, differential checks on three random tables, left-right reader safety, and full scenario replays.

## 📄 License

MIT. Fenwire Broadband and every neighbour, AS number and address here are invented: the AS numbers and addresses come from the ranges reserved for documentation.
