# 🚆 Rail Journey Planner

A journey planning engine for a simplified Great Britain intercity rail network, written in modern C++20. It answers "I'm at Wolverhampton at 08:00, how do I get to Edinburgh?" with two published algorithms, the **Connection Scan Algorithm** (fastest single answer) and **RAPTOR** (every trade-off between arrival time and number of changes). It respects each station's minimum connection time, walks or takes the Underground between London and Glasgow terminals, reacts to cancellations, delays and station closures without stopping queries already running, and serves batches of queries in parallel. A deliberately simple reference algorithm acts as a test oracle: all three must agree on hundreds of random journeys.

## 🏛 Architecture

```mermaid
flowchart LR
    G[Synthetic GB timetable<br/>generator, seeded] --> N
    F[GTFS-style feed<br/>stops, trips, stop_times, transfers] --> L[Feed loader<br/>validation with file:line errors] --> N
    N[(Network snapshot<br/>connections sorted by time,<br/>FIFO routes, footpath CSR)]
    D[Disruptions<br/>cancel, delay with recovery,<br/>close station] --> N2[(New snapshot)]
    N --> P[JourneyPlanner<br/>snapshot swap + batch pool]
    N2 -->|publish| P
    P --> C[Connection Scan<br/>earliest arrival]
    P --> R[RAPTOR<br/>Pareto: arrival x trains]
    C --> PS[Profile search<br/>departure board]
    C & R --> J[Journeys<br/>checked + formatted]
    O[Reference oracle<br/>no pruning] -. differential tests .-> C & R
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, `std::jthread`, `std::span`, clang-format; no third-party runtime dependencies.

## 🧩 The problem

Journey planners on station screens, operator apps and ticket machines all have to answer the same question within milliseconds, millions of times a day: *what is the best way from A to B if I leave now?* "Best" is not one thing. A passenger may prefer a direct train that arrives 30 minutes later over a journey with two changes, and a change that only just meets the minimum connection time at Birmingham New Street is a risk worth showing. When a train is cancelled or a station closes, answers must change straight away, without pausing the thousands of queries already in flight. This project builds that engine and shows, with tests and timings, that it gives the right answers.

## ✨ Features

- **Timetable model:** stations with minimum connection times (15 minutes at London terminals, 10 at Birmingham New Street and Manchester Piccadilly, 3 to 8 elsewhere), trips with arrival and departure per call, footpaths for cross-city transfers. Validation reports every problem at once (non-increasing times, duplicate ids, bad footpaths).
- **Indexes built once:** connections sorted by departure for CSA; routes for RAPTOR, where trips with the same calling pattern are split automatically if one overtakes another (RAPTOR needs first-in-first-out routes); footpaths and station-to-route lookups in compressed sparse row form.
- **Connection Scan Algorithm:** a single pass over the time-sorted connections with trip-boarded flags, early exit once nothing can beat the best arrival, and journey reconstruction.
- **RAPTOR:** round k = at most k trains, giving the full Pareto set of (arrival time, number of trains), with local and target pruning and binary search for the earliest catchable trip.
- **Profile search:** every non-dominated journey in a departure window, which is what a departure board needs ("07:45 is the last train that still gets you there by 12:03").
- **Shared transfer rules:** a minimum change time between two trains, no change time when staying on board, a walk only directly after a train or from the origin, walking at the start or end of a journey allowed. `check_journey` re-checks every returned journey against the timetable independently.
- **Disruptions:** cancel a trip, delay it from a given station with per-call recovery (taken out of dwell time so a train never leaves before it arrives), close a station (trains run through, footpaths close, trips left with one call are removed). Unknown ids are errors, not silent no-ops.
- **Snapshot isolation:** `JourneyPlanner::publish` swaps in the disrupted timetable under a mutex; running queries keep the `shared_ptr` snapshot they started with.
- **Parallel batches:** `std::jthread` workers pull chunks of queries from an atomic counter, each with its own algorithm scratch buffers; results match single-threaded answers exactly (tested at 1, 3 and 8 threads).
- **GTFS-style feeds:** reads and writes `stops.txt`, `trips.txt`, `stop_times.txt` and `transfers.txt` (RFC 4180 quoting, BOM, CRLF, columns in any order, rows sorted by `stop_sequence`), with `file:line` error messages.
- **Synthetic network:** 73 stations on the East Coast, West Coast, Midland and Great Western main lines plus CrossCountry, TransPennine, Northern and ScotRail links, with fast and stopping patterns both ways, peak extras and seeded run-time variation. `--density` scales frequency for load tests.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/rjp demo
./build/release/rjp plan --from WVH --to EDB --at 08:00
./build/release/rjp plan --from KGX --to EDB --at 07:00 --window 10:00
./build/release/rjp plan --from MAN --to NCL --at 08:00 --disrupt close:LDS
./build/release/rjp generate --out feed/ && ./build/release/rjp plan --gtfs feed/ --from PAD --to NCL --at 08:00 --algo csa
./build/release/rjp_bench
```

## 📟 Example output

Real output from the commands above. RAPTOR's two options for Wolverhampton to Edinburgh: the second arrives 6 minutes earlier but needs two changes, one with no spare time at all, which the planner points out.

```text
Wolverhampton -> Edinburgh Waverley, leaving after 08:00

Option 1 (2 train(s)):
  08:43  dep Wolverhampton (WVH)
         XC 1M02, 5 stop(s), 1h 19m
  10:02  arr Manchester Piccadilly (MAN)
  10:35  dep Manchester Piccadilly (MAN)
         TP 1S62, 6 stop(s), 3h 22m
  13:57  arr Edinburgh Waverley (EDB)
  = 5h 14m, 1 change(s), tightest connection has 23m spare

Option 2 (3 train(s)):
  08:05  dep Wolverhampton (WVH)
         AW 2H06, 1 stop(s), 19m
  08:24  arr Birmingham New Street (BHM)
  08:34  dep Birmingham New Street (BHM)
         XC 1E65, 4 stop(s), 2h 23m
  10:57  arr York (YRK)
  11:24  dep York (YRK)
         EC 1S20, 5 stop(s), 2h 27m
  13:51  arr Edinburgh Waverley (EDB)
  = 5h 46m, 2 change(s), tightest connection has 0m spare

RAPTOR: 5 rounds, 144 route scans, 752 stop visits, 38 us
```

A cross-London journey with walks/Underground hops at both ends of the trip:

```text
Swansea -> Glasgow Queen Street, leaving after 07:00

Option 1 (2 train(s)):
  07:37  dep Swansea (SWA)
         GW 1C35, 7 stop(s), 2h 51m
  10:28  arr London Paddington (PAD)
         walk / Underground transfer, 28m
  10:56  arr London Euston (EUS)
  11:15  dep London Euston (EUS)
         AW 1S39, 7 stop(s), 5h 04m
  16:19  arr Glasgow Central (GLC)
         walk / Underground transfer, 10m
  16:29  arr Glasgow Queen Street (GLQ)
  = 8h 52m, 1 change(s)
```

Closing Leeds re-routes Manchester to Newcastle via York (239 calls removed from the timetable):

```text
Disruptions: 0 cancelled, 0 delayed, 239 calls removed

Manchester Piccadilly -> Newcastle, leaving after 08:00

Option 1 (2 train(s)):
  08:50  dep Manchester Piccadilly (MAN)
         TP 1N19, 2 stop(s), 1h 15m
  10:05  arr York (YRK)
  10:28  dep York (YRK)
         EC 1S19, 3 stop(s), 1h 01m
  11:29  arr Newcastle (NCL)
  = 2h 39m, 1 change(s), tightest connection has 17m spare
```

Departure board (profile search), King's Cross to Edinburgh between 07:00 and 10:00:

```text
Departure board KGX -> EDB (7 non-dominated journeys)
  07:15 -> 11:57  4h 42m, 0 change(s)
  07:45 -> 12:03  4h 18m, 0 change(s)
  08:15 -> 12:55  4h 40m, 0 change(s)
  08:45 -> 13:03  4h 18m, 0 change(s)
  09:15 -> 13:51  4h 36m, 0 change(s)
  09:45 -> 14:02  4h 17m, 0 change(s)
  10:15 -> 14:56  4h 41m, 0 change(s)
```

### ⏱ Benchmark

`./build/release/rjp_bench` on an Apple M2 (8 cores), Release build, 2,000 random daytime queries per row (100 for the oracle), and 20,000 for the batch rows:

```text

density 1x: 1146 trains, 5951 connections, 50 routes
  CSA earliest arrival                      9.9 us/query
  RAPTOR full Pareto set                   17.9 us/query
  reference oracle (no pruning)            61.6 us/query
  batch RAPTOR, 1 thread(s)                 75250 queries/s (19958 answered)
  batch RAPTOR, 2 thread(s)                134330 queries/s (19958 answered)
  batch RAPTOR, 4 thread(s)                261888 queries/s (19958 answered)
  batch RAPTOR, 8 thread(s)                379084 queries/s (19958 answered)

density 4x: 4260 trains, 22408 connections, 53 routes
  CSA earliest arrival                     15.7 us/query
  RAPTOR full Pareto set                   22.8 us/query
  reference oracle (no pruning)           172.1 us/query
  batch RAPTOR, 1 thread(s)                 42960 queries/s (19981 answered)
  batch RAPTOR, 2 thread(s)                 78791 queries/s (19981 answered)
  batch RAPTOR, 4 thread(s)                152662 queries/s (19981 answered)
  batch RAPTOR, 8 thread(s)                231987 queries/s (19981 answered)
```

What the numbers say: CSA is the fastest way to get one answer (about 10 µs); RAPTOR costs roughly twice as much but returns the whole Pareto set; quadrupling the number of trains only adds about 25 to 60% to query time, because both algorithms stop as soon as nothing can beat the best arrival; the batch pool scales to about 5x on 8 cores (the M2's 4 efficiency cores account for the rest). The unpruned oracle is 6 to 11 times slower, which is why it is only used in tests.

## 🏗 Project structure

```text
rail-journey-planner/
├── include/rjp/        public headers
│   ├── network.hpp     timetable model + indexes (connections, FIFO routes, footpaths)
│   ├── csa.hpp         Connection Scan Algorithm
│   ├── raptor.hpp      RAPTOR, Pareto set over arrival and trains
│   ├── profile.hpp     departure-window profile search
│   ├── reference.hpp   unpruned oracle for tests
│   ├── journey.hpp     queries, legs, journey checker and formatter
│   ├── disruption.hpp  cancel / delay / close, parser for CLI specs
│   ├── planner.hpp     snapshot swap + parallel batch service
│   ├── gtfs.hpp        GTFS-style feed reader/writer
│   ├── generator.hpp   seeded synthetic GB timetable
│   ├── time.hpp        service-day times
│   └── result.hpp      Result<T> / Error
├── src/                implementations
├── apps/main.cpp       `rjp` CLI
├── bench/bench_main.cpp
├── tests/              51 GoogleTest cases (toy network with known answers, differential, disruption, feed, threading)
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Algorithms from the literature, implemented carefully:** CSA and RAPTOR with pruning, Pareto-optimal results, journey reconstruction, profile queries, and the edge cases that make them hard (minimum change times, walking only after a train, overtaking trains on one route).
- **Correctness you can see:** a toy network with hand-worked answers, an independent journey checker, and differential testing of three implementations on hundreds of random queries, all under AddressSanitizer and UBSan. The sanitizers caught a real iterator-invalidation bug in the generator during development.
- **Concurrency:** immutable snapshots shared through `shared_ptr`, copy-on-write updates for disruptions, `std::jthread` worker pool with an atomic work counter and per-thread scratch buffers, tested with a publisher thread swapping timetables during a batch.
- **Performance work with numbers:** CSR indexes, reusable buffers, binary search over FIFO routes, early termination, and a benchmark that compares algorithms and thread counts at two network sizes.
- **Production habits in C++:** strict warnings as errors (`-Wconversion -Wsign-conversion -Wshadow …`), RAII only, no raw `new`, `[[nodiscard]]`, a `Result` type with precise errors, portable determinism (no `std::uniform_int_distribution`, whose output differs between standard libraries), CMake presets and CI on GCC and Clang.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev   # Debug + ASan/UBSan
/tmp/daily-projects-venv/bin/clang-format --dry-run --Werror $(git ls-files '*.cpp' '*.hpp')
```

## 📄 License

MIT, see [LICENSE](LICENSE). Station names are real places; the timetable, train ids and run times are synthetic.
