# 🏁 Race Timing Engine

A C++20 chip timing engine for mass-participation running events. It takes 588,000 raw antenna reads from six gantries, puts six unreliable mat clocks right, works out which reads belong to which runner, and publishes 11,852 official times — leaving 35 results for a timekeeper to look at instead of 12,000. Everything is written from scratch with nothing beyond the standard library.

The hard part is not the stopwatch. It is that a chip under a gantry answers fourteen times, mats send their reads minutes late and out of order, one mat's clock steps mid-race, chips get read in bags they are travelling in, two runners turn up wearing the same number, and somebody cuts the course at a pace that still looks believable.

## 🏛 Architecture

```mermaid
flowchart LR
    M[Mats: raw antenna reads<br/>late, out of order] --> P[Ingest<br/>sharded by chip]
    S[Sync pulses] --> C[Clock fit<br/>in pieces if it stepped]
    C --> P
    P --> X[Crossings<br/>reads clustered per mat]
    X --> H[Chain picker<br/>which crossings are this runner's]
    H --> R[Results: splits, chip and gun time,<br/>estimates for missed mats]
    R --> A[Checks: cut course, cloned chip,<br/>stray read, missed mat]
    R --> L[Live positions<br/>overall, category, club teams]
    R --> T[Relay legs and handovers]
    M & S --> V[(Archive of the raw reads<br/>checksummed, replayable)]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, clang-format, `std::jthread`, bounded queues with back-pressure, Fenwick tree

## 🧩 The problem

Marshgate Timing, an invented UK timing company, times the Marshgate Half Marathon: 12,750 entrants, six timing points, one gun. Each chip is read by four antennas, many times per crossing, and the reads arrive over a mobile connection that drops and then catches up.

What a timekeeper actually gets wrong, and what this engine is built to handle:

- **Mat clocks.** They are cheap boxes. They start a few seconds off and drift, and this one steps 1.4 s in the middle of the race. Out by two seconds is the difference between a club record and a near miss.
- **One crossing, many reads.** Collapsing them wrongly turns one runner into two, or moves their time by a stride.
- **Reads that are not the runner.** A chip in a bag by the gantry, last year's number on a spectator, a second runner in a cloned number. Taking the earliest read at each mat — the obvious rule — sends split times backwards and puts hundreds of results on somebody's desk.
- **Missed reads.** A mat misses roughly one chip in eighty. The runner still wants their 10K split, and if the mat they missed was mandatory, their result.
- **Cheating.** Leaving the course and rejoining saves three kilometres and still leaves a believable pace.
- **Challenges, weeks later.** "Your mat had me at 1:58." You need to be able to prove the answer, not restate it.

## ✨ Features

- **Clocks fitted in pieces.** One line per clock, until the residual says a line will not do; then the pulses are split at the best breakpoint and each piece fitted on its own. The mat that stepped is **repaired, not thrown away**, which is the difference between 35 held results and 11,000.
- **Crossings from clusters of reads,** stamped at the first read of the cluster — the line is crossed at the front of a cluster, not under the antenna — with clusters held open for late deliveries.
- **The most plausible chain of crossings per runner,** chosen by enumerating every combination: the most timing points, then the fewest impossible segments, then the most reads behind them, then the tightest in time. Stray reads lose to real crossings because a real crossing is read fourteen times and a chip in a bag once.
- **Missed splits worked out from pace** and marked estimated; a missed start falls back to gun time, which is never faster than the truth, marked provisional.
- **Five checks, with the serious ones separated from the notes:** a cut course spotted from the runner's *own* pace, a cloned number from a second set of crossings a consistent distance away, missed mandatory mats, impossible speeds, and stray reads (recorded, not held).
- **Relay legs and club team scoring:** legs joined into team times, early handovers caught, first three to count for each club.
- **Live positions** from a Fenwick tree: a place among 12,000 finishers in 37 ns rather than re-sorting the field.
- **A checksummed archive of the raw reads,** written atomically, which replays to the same results to the millisecond.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/marshgate time             # time the whole race and publish results
./build/release/marshgate clocks           # mat clock fits and the error they leave
./build/release/marshgate audit            # every check, against what really happened
./build/release/marshgate relay            # relay legs and the club team race
./build/release/marshgate archive          # write, reload and replay the raw reads
./build/release/marshgate bench            # ingestion and live positions
```

## 📟 Example output

Release build on an Apple M2 laptop. The race is synthetic and reproducible from its seed.

```text
$ marshgate time
Marshgate Half Marathon, 12750 entrants, 588176 mat reads
gun at 09:30:00.000, 6 timing points over 21097 m

Reads
  accepted 588176, crossings 70323, late reads 6, unknown chips 0
  ingest 00:00:00.030 on 4 workers (19481805 reads/s), results built in 00:00:00.010

Results
  official finishers      11852
  held for review            35
  provisional times         694
  did not finish            393
  did not start             470
  splits estimated          558
  splits still missing     3898

Leading finishers
 pos     bib  name                  club                    cat    cat pos          chip           gun
   1    8876  Bethan Nkemelu        Calder Valley Striders  V40M         1  01:01:38.695  01:06:17.790
   2    3764  Priya Thurlow         Brindle Fell AC         U20M         1  01:02:30.202  01:11:35.588
   3    7630  Hamza Kowalski        Dovestone Runners       V60W         1  01:02:39.106  01:04:18.087
```

One runner's card, segment by segment:

```text
Bib 8876  Bethan Nkemelu  (Calder Valley Striders)  V40M
Status: finished

timing point       time of day       elapsed       segment        pace  source     reads
Start             09:34:39.095  00:00:00.000             -           -  measured       5
5K                09:48:17.107  00:13:38.012  00:13:38.012     2:43/km  measured      14
10K               10:02:41.752  00:28:02.657  00:14:24.645     2:52/km  measured      13
Quayside 15K      10:17:49.665  00:43:10.570  00:15:07.913     3:01/km  measured       7
18K               10:26:38.640  00:51:59.545  00:08:48.975     2:56/km  measured       8
Finish            10:36:17.790  01:01:38.695  00:09:39.150     3:07/km  measured       5

Chip 01:01:38.695   gun 01:06:17.790   average 2:55/km
```

### The clocks

```text
  mat              offset ms   drift ppm   pieces   worst residual   usable
  Start              -1902.6       -19.8        1               26   yes
  5K                 -2568.4        44.3        1               17   yes
  10K                 -978.8        17.9        2               15   yes
  Quayside 15K       -2281.1        44.4        1               28   yes
  18K                -1147.4       -74.4        1               22   yes
  Finish              2006.1        44.2        1               20   yes

  69150 crossings checked against the truth: mean error 34 ms, worst 46563 ms
```

Every mat started between one and two and a half seconds out and drifted by up to 80 parts per million — about a quarter of a second over a four-hour race. The 10K mat is the one that stepped: fitted in two pieces, its worst pulse sits 15 ms from its own line, and the mat stays in use. The worst crossing error of 46 s is not a clock at all; it is a stray read, dealt with below.

### What the checks caught

Measured against what the simulator actually planted, which the engine never sees:

```text
Checks
     997  a read away from the runner's own crossing        noted only
      40  missed a mandatory timing point                   result held
      10  covered a segment faster than anyone can run      result held
       9  one chip appears to be on two runners             result held
       5  a segment far faster than the rest of their race  result held

Against what really happened
  course cutters caught   5 of 6
  cloned chips caught     2 of 2
  stepped clocks fitted   1 of 1 in pieces, 0 mats refused
  chip times: 10492 checked, median error 1 ms, 99th 2 ms, worst 1919999 ms
  2 of them out by more than a second (a stray read taken for a crossing)
  estimated splits: 521 checked, mean error 38.9 s, worst 514.8 s
```

- **Published times are right to the millisecond** for all but two of 10,492 checked finishers. The two exceptions are runners whose finish was taken from a stray read; both are among the nine results flagged as a possible cloned chip, so a timekeeper sees them.
- **Five of six course cutters are caught**, four of them only by comparing a runner against their own pace rather than against a world record. The sixth cut less and is indistinguishable from a strong finish.
- **Both cloned chips are found,** along with seven results where two stray reads happened to look like a second runner. Nine cases to check in a field of 12,750 is a morning's work; the alternative rule — any duplicate crossing is a clone — raised 1,006.
- **Estimated splits are 39 s out on average,** which is honest for a split worked out from a pace over 5 km, and they are labelled as estimates wherever they appear.
- **997 stray reads are recorded and ignored**, because holding a result over a read that did not change its time helps nobody.

### Speed

```text
Ingestion of 588176 reads
  workers   seconds   reads/s   deepest queue   waits
        1     0.053   11002959            4096     142
        2     0.036   16219467            4096     129
        4     0.034   17237863            4096      21
        8     0.028   21055227            4096       1

Live positions for 11852 finishers, each asking their place as they cross
  Fenwick tree     0.0004 s   (    37 ns each)
  re-sort          0.1133 s   (  9556 ns each)
```

A whole race is timed in 30 ms, so the engine is never the reason a result is late. The gain from more threads is modest — 11 to 21 million reads a second — because the work per read is small; the threads are there so that a burst from six mats cannot outrun one reader, and the `waits` column shows the feed being slowed down rather than memory being eaten. Handing reads over in chunks of 512 rather than one at a time was worth 2.4×: before that, the queue's own lock cost more than correcting a clock, and *adding* workers made it slower.

Positions during the race are the other place where the obvious implementation does not hold: re-sorting the field for each finisher is 260 times slower than a prefix sum over time buckets, and gets worse as the field grows.

### Replaying a race

```text
  marshgate.rtarc: 12.4 MB, written in 0.07 s, loaded in 0.10 s
  replayed in 0.04 s: 0 of 12750 results differ
```

The archive holds the raw reads and sync pulses, not the results. Re-running the engine over them reproduces all 12,750 results exactly, which is what answers a challenge three weeks later — and means a fix to the engine can be applied to a race that has already been run.

## 🏗 Project structure

```text
race-timing-engine/
├── include/rt/
│   ├── clock.hpp         # race-day time, sync pulses, piecewise clock fitting
│   ├── model.hpp         # course, mats, entrants, reads, splits, results, flags
│   ├── crossings.hpp     # clusters of reads to crossings, with late deliveries
│   ├── chain.hpp         # which crossings are this runner's own race
│   ├── results.hpp       # splits, chip and gun time, estimates, judging, relays
│   ├── integrity.hpp     # the checks and what they found
│   ├── leaderboard.hpp   # Fenwick rank index, categories, club team scoring
│   ├── pipeline.hpp      # sharded ingestion with bounded queues
│   ├── snapshot.hpp      # checksummed, atomically written race archive
│   ├── simulator.hpp     # a messy race day, with the truth kept for checking
│   └── report.hpp        # the text output above
├── src/                  # implementations (about 1,900 lines)
├── apps/main.cpp         # the marshgate command
├── tests/                # 107 GoogleTest cases
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Getting a messy real-world problem right,** not just fast: clock steps, late and out-of-order delivery, reads that belong to nobody, and rules a timekeeper would recognise.
- **Choosing an algorithm to fit the size of the problem:** exhaustive search where the space is six mats wide, a Fenwick tree where a sort would be quadratic, least squares with a breakpoint search where a single line fails.
- **Measurement before claims:** every number here comes from running the code, including the ones that show a design doing worse — one thread beating four before the queue was fixed, and the course cutter who got away.
- **Honest evaluation against ground truth,** with false positives counted beside the catches, because a check that flags 1,006 results finds nothing.
- **Safe, modern C++:** RAII throughout, no raw `new`, `std::span`, `std::jthread` with a bounded queue, `[[nodiscard]]`, and strict warnings as errors under Apple clang, GCC and Clang.
- **Defensive file handling:** checksums, every length checked against what is left of the file, atomic replacement, and tests that truncate and corrupt archives on purpose.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev -j 8   # Debug + ASan/UBSan
make format-check                                                            # clang-format 19.1.7
```

107 tests cover time formatting and parsing, clock fits that drift, step and are simply broken, read clustering with out-of-order and late reads, chain selection against strays and clones, missing-split estimation, cut-off and relay judging, every check and what it declines to flag, rank ties and club scoring, worker counts giving identical answers, back-pressure, and archives that are truncated, corrupted, empty or not archives at all.

## 📄 License

MIT. Marshgate Timing, the Marshgate Half Marathon, its runners and their clubs are invented.
