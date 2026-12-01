# 🗃 Product Catalogue Cache

A thread-safe, in-memory cache written from scratch in C++20 for the product pages of Orchard & Loom, an invented UK homeware shop. It implements four eviction policies (LRU, segmented LRU, ARC and W-TinyLFU), TTL expiry on a hierarchical timing wheel, and single-flight loading so that a cold best-seller triggers one database query rather than hundreds. A trace simulator replays realistic shop traffic (steady demand, flash sales, crawler scans and shoppers revisiting items) against every policy and against Belady's clairvoyant optimum, so the choice of policy is backed by measurements rather than by reputation.

## 🏛 Architecture

```mermaid
flowchart LR
    A[Product API threads] --> SF{Single-flight<br/>one loader per key}
    SF --> DB[(Catalogue DB)]
    A --> H[hash key] --> S[Shard i<br/>mutex + map]
    S --> P[Eviction policy<br/>W-TinyLFU / ARC / SLRU / LRU]
    P --- F[Frequency sketch<br/>4-bit count-min + doorkeeper]
    S --> W[Timer wheel<br/>TTL expiry]
    T[Trace generator] --> SIM[Simulator + Belady OPT] --> P
```

Design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, clang-format, std::jthread, std::latch, std::shared_future

## 🧩 The problem

The shop's catalogue has 200,000 products, but memory for only 1-5% of them. Which 1-5%?

- On a normal day popularity follows a long tail, so "most frequently used" matters.
- During a **flash sale** a different set of products becomes hot for an hour and then cools.
- **Search-engine crawlers** walk every product id in order. Under LRU each crawled page pushes out a best-seller.
- **Shoppers** flip between the few products they just viewed, so recency matters too.
- When a best-seller's entry expires during peak traffic, hundreds of requests miss at the same moment and can overload the database (a "cache stampede").

## ✨ Features

- **Four eviction policies behind one interface:** LRU, segmented LRU (probation and protected segments), ARC (adaptive recency/frequency split with ghost lists) and W-TinyLFU (1% LRU window, frequency-based admission into a segmented main space).
- **Frequency sketch:** count-min sketch with 4-bit counters packed sixteen to a 64-bit word, periodic halving so old popularity fades, and a doorkeeper Bloom filter that keeps one-hit wonders out of the counters.
- **Sharded, thread-safe store:** power-of-two shards, each with its own mutex, hash map, policy and timer wheel; key validation (memcached rules) and a value size limit.
- **TTL expiry:** four-level hierarchical timing wheel (O(1) schedule and cancel, overflow list for deadlines beyond 46 hours) plus lazy expiry on read.
- **Single-flight `get_or_load`:** concurrent misses on one key wait on the leader's `shared_future`; loader errors reach every waiter and are never cached.
- **Text protocol and REPL:** `GET`, `SET`, `SETEX`, `DEL`, `TTL`, `STATS`, `QUIT` with Redis-style replies.
- **Simulator:** deterministic traces for four traffic shapes, every policy compared with Belady's optimum.
- **Benchmarks** for the sketch, each policy and the sharded cache at 1 to 8 threads.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/pcc compare --capacity-pct 1     # every policy on every workload
./build/release/pcc sim --workload crawler --policy wtinylfu
./build/release/pcc demo                         # 8 threads reading through the cache
./build/release/pcc repl                         # type commands on stdin
```

Or use the `Makefile`: `make test`, `make compare`, `make bench`, `make demo`.

## 📟 Example output

All numbers below were produced by running the commands shown on an Apple M2 laptop (release build).

### Hit ratio by policy (`pcc compare`, 200,000 products, 2,000,000 requests per workload)

Cache = **1%** of the catalogue (2,000 entries). Best online policy in bold.

| Workload | LRU | SLRU | ARC | W-TinyLFU | Belady OPT (ceiling) |
|---|---:|---:|---:|---:|---:|
| steady | 36.74% | 46.29% | 46.32% | **46.58%** | 56.15% |
| flash-sale | 50.35% | 59.59% | **60.25%** | 59.13% | 67.40% |
| crawler | 23.03% | 32.20% | **32.54%** | 32.21% | 40.70% |
| browsing | 68.31% | **68.75%** | 68.45% | 66.76% | 77.97% |

Cache = **5%** of the catalogue (10,000 entries):

| Workload | LRU | SLRU | ARC | W-TinyLFU | Belady OPT (ceiling) |
|---|---:|---:|---:|---:|---:|
| steady | 55.39% | 62.25% | 61.81% | **63.05%** | 73.62% |
| flash-sale | 68.18% | **72.64%** | 72.36% | 71.73% | 80.90% |
| crawler | 35.56% | 43.64% | 43.86% | **44.10%** | 55.61% |
| browsing | 77.63% | 78.06% | 78.10% | **80.97%** | 86.54% |

**What this shows**

- Plain LRU is the clear loser everywhere: at 1% capacity it serves **9-10 points fewer requests** than any scan-resistant policy on steady and crawler traffic, which means roughly 14-18% more database queries.
- There is **no single winner** among the scan-resistant policies. W-TinyLFU leads on steady traffic and at 5% capacity on three of four workloads; ARC adapts faster to flash sales; SLRU is close behind both at a fraction of the code. I kept W-TinyLFU as the default for its bounded memory and scan resistance (reasons in [ARCHITECTURE.md](docs/ARCHITECTURE.md)) and say so openly rather than tuning the workloads until it wins.
- Belady's optimum shows the remaining headroom: 7-10 points at 1% capacity. An adaptive window (Caffeine-style hill climbing) is the obvious next step.

### W-TinyLFU on the crawler workload (`pcc sim --workload crawler --policy wtinylfu`)

```
workload   crawler
policy     W-TinyLFU
capacity   2000
requests   2000000
hits       644169
hit ratio  0.3221
evictions  1353831
ns/request 98.9
window     20 entries
admitted   41212
rejected   1312619
sketch     4608 bytes, 170 agings
```

The admission filter turned away **1.31 million** candidates (mostly crawled pages) and admitted 41,212, using a 4.6 KB sketch.

### Read-through demo (`pcc demo`)

```
8 threads x 20000 product-page reads (Zipf 0.9 over 50000 SKUs, cache 2000)
catalogue DB queries   73301 (45.8% of reads)
coalesced waits        30
throughput             52866 reads/s
```

Throughput here is bounded by the simulated 200 µs database call on each miss, which is the point: every hit avoids one.

### Protocol session (`pcc repl`)

Commands were piped in on stdin; they are shown here with `>` in front of each reply.

```
> SET sku-1042 {"name":"Oak dining table","price_gbp":449.00}
+OK
> GET sku-1042
${"name":"Oak dining table","price_gbp":449.00}
> SETEX basket-77 30000 3 items
+OK
> TTL basket-77
:30000
> TTL sku-1042
:-1
> GET sku-9
(nil)
> DEL sku-1042
:1
> FLUSHALL
-ERR unknown command 'FLUSHALL'
```

### Benchmarks (`make bench`, Apple M2, release build)

| Benchmark | Latency | Throughput |
|---|---:|---:|
| Frequency sketch increment + estimate | 17.3 ns/op | 57.8M ops/s |
| LRU policy, single thread | 53.5 ns/request | 18.7M requests/s |
| SLRU policy, single thread | 47.2 ns/request | 21.2M requests/s |
| ARC policy, single thread | 103.2 ns/request | 9.7M requests/s |
| W-TinyLFU policy, single thread | 93.7 ns/request | 10.7M requests/s |
| ShardedCache get-or-put, 1 thread | 282 ns/op per thread | 3.55M ops/s |
| ShardedCache get-or-put, 2 threads | 412 ns/op per thread | 4.86M ops/s |
| ShardedCache get-or-put, 4 threads | 511 ns/op per thread | 7.83M ops/s |
| ShardedCache get-or-put, 8 threads | 1203 ns/op per thread | 6.65M ops/s |

Throughput scales to 4 threads and flattens at 8 (the M2 has 4 performance cores; the other 4 are efficiency cores). Policy bookkeeping uses `std::list`, so ARC and W-TinyLFU pay for pointer chasing; an intrusive list would roughly halve that.

## 🏗 Project structure

```
product-catalogue-cache/
├── include/pcc/          public headers
│   ├── policy.hpp        EvictionPolicy + LRU, SLRU, ARC, W-TinyLFU
│   ├── frequency_sketch.hpp
│   ├── lru_list.hpp      O(1) recency list shared by all policies
│   ├── timer_wheel.hpp   hierarchical timing wheel
│   ├── sharded_cache.hpp thread-safe store + single-flight
│   ├── protocol.hpp      text protocol parser/executor
│   ├── simulator.hpp     trace replay + Belady OPT
│   ├── workload.hpp      synthetic shop traffic
│   └── random.hpp, hash.hpp, clock.hpp, types.hpp
├── src/                  implementations
├── apps/main.cpp         pcc CLI: compare, sim, demo, repl
├── bench/bench_main.cpp  benchmarks
├── tests/                78 GoogleTest cases
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Systems design with measured trade-offs:** four eviction algorithms from the research literature, compared against the theoretical optimum on realistic traffic, with an honest write-up where the chosen design does not win.
- **Concurrency:** lock sharding, single-flight request coalescing with `std::shared_future`, exception propagation across threads, concurrency tests with `std::latch` under AddressSanitizer.
- **Data structures:** packed count-min sketch, Bloom filter, hierarchical timing wheel, O(1) LRU lists, Belady's algorithm with next-use indexing.
- **Modern, safe C++20:** RAII, no raw `new`/`delete`, `std::span`, `std::string_view`, `std::optional`, `std::variant` + `std::visit`, `std::jthread`, `[[nodiscard]]`, strict warnings as errors (`-Wconversion -Wsign-conversion -Wold-style-cast`).
- **Testing discipline:** property tests against reference models, parameterised tests over every policy and capacity, sanitizers in CI on GCC and Clang.
- **Reproducibility:** hand-written RNG so traces are bit-identical on libstdc++ and libc++.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev
```

The `dev` preset builds with AddressSanitizer and UndefinedBehaviorSanitizer. 78 tests cover the sketch, every policy (including 16 property-test cases), the simulator and Belady bound, the timer wheel against a reference model, the sharded cache (TTL, eviction, validation, single-flight, concurrent access) and the protocol.

## 📄 License

MIT. See [LICENSE](LICENSE). Orchard & Loom is not a real company.
