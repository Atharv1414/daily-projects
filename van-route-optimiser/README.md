# 🚐 Parcel Van Route Optimiser

A route planner for a parcel depot, written in modern C++20. Each morning the depot has a few hundred drops (homes and businesses, each with a parcel count and a delivery window) and a fleet of vans with limited space and a ten-hour shift. The optimiser decides how many vans go out, which stops each van takes and in what order, so every parcel arrives inside its window at the lowest cost for the day. It builds a first plan with two classic heuristics, improves it with local search and then runs an **Adaptive Large Neighbourhood Search** on several threads. Every plan is re-checked by an independent simulator, and on small instances the search is tested against an exact solver.

![Routes for 400 drops from the Daventry hub](docs/routes.svg)

## 🏛 Architecture

```mermaid
flowchart LR
    G[Generator<br/>400 drops around 11 towns,<br/>seeded, portable RNG] --> I
    C[stops.csv<br/>file:line validation] --> I
    I[(Instance<br/>distance, time, cost matrices<br/>k-nearest neighbour lists)]
    I --> NN[Nearest neighbour]
    I --> CW[Clarke-Wright savings]
    CW --> LS[Granular local search<br/>relocate, or-opt, swap,<br/>2-opt, 2-opt*]
    LS --> P[Parallel multi-start<br/>std::jthread workers]
    P --> A1[ALNS worker 1] & A2[ALNS worker 2] & A3[ALNS worker n]
    A1 & A2 & A3 --> B[Best plan]
    B --> K[Independent checker<br/>+ KPIs]
    K --> O[Driver manifests<br/>routes.csv, SVG map]
    E[Exact solver<br/>n ≤ 8] -. oracle in tests .-> A1
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest, AddressSanitizer + UBSan, `std::jthread`, `std::stop_token`, `std::span`, clang-format; no third-party runtime dependencies.

## 🧩 The problem

A parcel van costs about £65 a day before it turns a wheel, then 32p a kilometre and £14.50 an hour for the driver. A depot that sends out one van too many every day spends £16,000 a year for nothing, and a plan that misses a business's "goods in closes at noon" window means a failed delivery and a second trip. Planners face the **vehicle routing problem with time windows** (VRPTW): it is NP-hard, so no method finds the guaranteed best plan for 400 stops in the minutes before the vans load. The question is how close a well-engineered heuristic gets, how fast, and how you prove its plans are actually legal.

## ✨ Features

- **Realistic synthetic day:** 400 drops around Northampton, Rugby, Banbury, Leamington Spa, Kettering and six more towns, plus rural drops; 72% homes (1 to 6 parcels; all-day, morning, afternoon or paid one-hour windows) and 28% businesses (4 to 24 parcels, some pallet-sized, open 09:00 to 17:00 or until noon). Doorstep time grows with the parcel count.
- **Travel model:** haversine distance × 1.3 road circuity, slower urban speed for the first 4 km of each leg, 90 seconds to park at each stop. Everything is integer seconds and pence, so results are exact and reproducible.
- **Portable randomness:** a hand-written xoshiro256** generator, because `std::uniform_int_distribution` gives different numbers on libstdc++ (CI) and libc++ (macOS). The same seed gives the same day and the same plan everywhere.
- **O(1) insertion checks:** each route caches the latest start time at every stop that keeps the rest of the route on time (Savelsbergh's forward time slack), so "can this stop go here?" costs a few comparisons instead of re-simulating the route. A property test checks it against full simulation for thousands of random insertions.
- **Construction:** time-oriented nearest neighbour, and Clarke-Wright parallel savings with feasibility checks on every merge.
- **Granular local search:** relocate, or-opt (segments of 2 and 3), swap, 2-opt and 2-opt*, tried only between a customer and its 15 nearest neighbours. Moves are priced in O(1) from the cost matrix; only improving moves are rebuilt and checked.
- **Adaptive Large Neighbourhood Search:** four destroy operators (random, worst detour, related by distance/time/size, empty a whole van) and four repair operators (greedy, regret-2, regret-3, noisy greedy) with roulette-wheel selection and adaptive weights, simulated-annealing acceptance and local search on every new best plan.
- **Cached insertion engine:** repair keeps a customer × route table of best insertions and only recomputes the column of the route that changed.
- **Parallel multi-start:** `std::jthread` workers with their own seeds; the best plan wins, ties go to the lowest worker so results do not depend on thread timing. Honors a caller's `std::stop_token` and a wall-clock limit.
- **Exact oracle:** for up to 8 customers, best route per subset (all orders) plus a set-partition DP over subsets with a van limit. ALNS must match it on 8 random instances.
- **Independent checker and outputs:** every plan is re-simulated from scratch (each customer exactly once, capacity, windows, shift, fleet size). Driver manifests, `routes.csv` and an SVG map. `vro check` validates a plan produced anywhere else.
- **Unservable stops:** a stop no van can reach in time is left unassigned at a £1,000 penalty and reported, instead of being forced into an illegal route.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/vro demo
./build/release/vro generate --customers 400 --seed 7 --out data/
./build/release/vro solve --stops data/stops.csv --threads 8 --iterations 3000 \
    --routes routes.csv --svg routes.svg --manifest 2
./build/release/vro check --stops data/stops.csv --routes routes.csv
./build/release/vro compare --customers 800 --vans 40
```

Options: `--vans`, `--capacity`, `--iterations` (per worker), `--threads`, `--time-limit` (seconds), `--solver-seed`, `--customers`, `--seed`.

## 📟 Example output

Real output of `./build/release/vro demo` on an Apple M2 (400 drops, 2,164 parcels, up to 16 vans of 180 parcels):

```text
method                      vans  missed        km     day cost   per drop  seconds
nearest neighbour             14       0    2184.1   £3,087.69     £7.71     0.00
Clarke-Wright savings         16       0    1565.5   £2,828.69     £7.07     0.01
savings + local search        16       0    1511.5   £2,782.98     £6.95     0.00
ALNS, 1 thread                13       0    1335.4   £2,486.15     £6.21     0.79
ALNS, best of 8 threads       13       0    1318.2   £2,471.52     £6.17     1.40

best of 8 ALNS workers (worker 3), 24000 iterations in 1.351 s

vans used        13 of 16 (capacity floor 13)
stops served     400 of 400
parcels          2164  load factor 92.5%
distance         1318.2 km
driving          50.2 h   doorstep 33.0 h   waiting 16.8 h
stops per van    30.8
cost of the day  £2,471.52  (£6.17 per drop)
objective (ex doorstep) £1,994.28
independent check: all constraints met

operator      used  new best  weight
random         826         4    4.17
worst          806         8    3.70
related        855         2    4.57
route          513         3    1.98
greedy         596         2    3.73
regret-2       965         8    4.37
regret-3       848         7    3.88
noisy greedy   591         0    3.10
```

What the numbers say:
- **ALNS saves £357 a day (12.6%) against savings + local search**, mostly by sending out **13 vans instead of 16**. 13 is the capacity floor (2,164 parcels / 180 per van), so the van count cannot go lower; the remaining gap to the unknown optimum is in kilometres.
- **Savings gives shorter routes than nearest neighbour but uses more vans** (16 vs 14). It merges routes to save distance; with tight windows many end-to-start merges become infeasible, leaving short routes that each cost a full day rate. Local search cannot fix that on its own because removing a van needs many stops to move at once. This is exactly the case the "empty a whole van" destroy operator is for.
- **Regret insertion earns its cost:** regret-2 and regret-3 produced 15 of the 17 new best plans in the winning worker.

A driver's sheet from the same run (`--manifest 2`):

```text
Van 2: 43 stops, 162 parcels, 146.7 km, leaves 08:00, back 17:21
  #  stop   town                 window        arrive  wait  parcels
  1  C0102  Rural                08:00-12:00   08:42    0m     6
  2  C0001  Leamington Spa       08:00-12:00   09:05    0m     5
  3  C0335  Leamington Spa       09:00-17:00   09:17    0m    19
  4  C0320  Leamington Spa       08:00-17:45   09:34    0m     1
  ...
```

### ⏱ Benchmarks

`cmake --preset release -DBUILD_BENCHMARKS=ON && cmake --build --preset release && ./build/release/vro_bench` on an Apple M2 (4 performance + 4 efficiency cores):

```text
stops      matrix ms savings ms      LS ms    ALNS it/s  Schedule ns
200              3.0        5.2        1.8         9783          3.2
400              5.3       11.1        2.8         3919          3.5
800             19.7       49.3        6.3         2251          1.5

parallel multi-start, 400 stops, 3000 iterations per worker
threads     seconds    best worker   worst worker
1              0.72     £1,994.68     £1,994.68
2              0.82     £1,994.68     £2,026.52
4              0.90     £1,994.68     £2,039.91
8              1.40     £1,994.68     £2,070.67
```

- An insertion feasibility check costs about 3 nanoseconds, which is what makes a repair of 50 customers into 13 routes cheap enough for ~4,000 ALNS iterations a second at 400 stops.
- Different seeds end up to 3.8% apart, which is why multi-start is worth having: 4 workers cost 25% more wall time than one (8 workers 94%, as half the M2's cores are efficiency cores) and protect against an unlucky seed.

## 🏗 Project structure

```
van-route-optimiser/
├── include/vro/
│   ├── core.hpp            # seconds, pence, Result<T>, HH:MM and £ formatting
│   ├── rng.hpp             # portable xoshiro256** with exact bounded sampling
│   ├── instance.hpp        # stops, fleet, travel model, matrices, neighbour lists
│   ├── route.hpp           # route simulation and the O(1) insertion Schedule
│   ├── solution.hpp        # plans, objective, independent checker, KPIs
│   ├── construct.hpp       # nearest neighbour, savings, greedy/regret insertion
│   ├── local_search.hpp    # granular relocate, or-opt, swap, 2-opt, 2-opt*
│   ├── alns.hpp            # destroy/repair operators, adaptive weights, annealing
│   ├── solver.hpp          # parallel multi-start, exact solver for tiny instances
│   └── data.hpp            # generator, CSV in/out, manifests, SVG map
├── src/                    # one .cpp per header
├── apps/main.cpp           # the vro command line tool
├── bench/bench_main.cpp    # timings and multi-start quality
├── tests/                  # 71 GoogleTest cases incl. property and oracle tests
└── docs/                   # ARCHITECTURE.md, routes.svg
```

## 🎯 Skills demonstrated

- **Algorithm engineering:** turning published operations-research methods (Clarke-Wright, Savelsbergh slack, granular neighbourhoods, Ropke & Pisinger ALNS) into fast, readable code, with measured gains at each stage.
- **Performance thinking:** O(1) feasibility and move pricing, cached insertion tables, flat row-major matrices, integer arithmetic, and benchmarks that justify each choice.
- **Correctness under heuristics:** an independent checker on every plan, property tests against full simulation, and an exact solver as an oracle, so "faster" never quietly means "wrong".
- **Modern, safe C++:** RAII and value types only, `std::span`, `std::optional`, a `Result<T>` error type, `[[nodiscard]]`, `std::jthread` with `std::stop_token`, strict warnings as errors and clean ASan/UBSan runs.
- **Concurrency done deliberately:** workers share nothing mutable, results are deterministic for a seed regardless of thread timing, and a bug where a `jthread` pool stopped its own workers on destruction was caught by a test and fixed.
- **Business framing:** costs in pounds per van, per kilometre and per driver hour, cost per drop, load factor, and a clear account of where the savings come from.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev
```

The `dev` preset builds with AddressSanitizer and UndefinedBehaviorSanitizer. 71 tests cover time and money formatting, the portable RNG, instance validation (every problem reported at once), matrix and neighbour-list invariants, hand-worked route timings, the O(1) insertion check against full simulation (property test over 6 seeds), the checker catching each kind of broken plan, all four insertion methods and destroy operators, local search never worsening a plan, ALNS determinism and improvement, ALNS reaching the exact optimum on 8 random instances, parallel determinism, stop requests, time limits, CSV round trips with `file:line` errors, and the reports.

## 📄 License

MIT. The depot, customers and costs are synthetic; town coordinates are approximate.
