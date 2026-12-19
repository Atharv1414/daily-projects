# 📦 Trailer Load Planner

A load planner for multi-drop articulated lorries, written from scratch in C++20. It reads a warehouse manifest (UK and Euro pallets, half pallets, roll cages and loose cartons for several shops on one route), works out where every unit should stand in a 13.6 m trailer, and proves that the plan is legal and practical: nothing overlaps, everything stands on something solid, fragile goods carry nothing, no pallet is crushed past its rating, each shop's goods can come out of the rear doors without moving anyone else's, and no axle of the 44-tonne rig is overloaded. It is built around Pennyfold Stores, an invented Midlands grocer that delivers from a Daventry distribution centre to five high-street shops.

![Load plan: top and side views coloured by drop, with axle loads](docs/load-plan.svg)

## 🏛 Architecture

```mermaid
flowchart LR
    M[Manifest CSV<br/>WMS export] --> P[Parser<br/>line + column errors]
    G[Generator<br/>seeded synthetic routes] --> P
    P --> E[Expand qty<br/>into units]
    E --> S{Multi-start search<br/>std::jthread pool}
    S -->|restart r: order + rule| X[Extreme-point packer<br/>support, stacking, drop order]
    X --> B[Axle balance<br/>slide load to the doors]
    B --> S
    S -->|best plan, seed-only| V[Independent validator]
    V --> R[Text report · plan CSV · SVG]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest (parameterised tests), AddressSanitizer + UBSan, clang-format, `std::jthread`, `std::atomic`, `std::span`, `std::optional`, a small `Result` type

## 🧩 The problem

A transport office loads dozens of trailers a night, and the loader usually decides where things go. Three things go wrong, and each costs real money:

1. **The last shop's goods are behind the first shop's.** On a five-drop route the driver has to unload and reload pallets at every stop, which adds 20 to 40 minutes and risks damage.
2. **The trailer is legal on weight but not on axles.** A load of 20 tonnes is far under the 29-tonne payload, but if it is all packed against the headboard the tractor's steer axle goes over 8 tonnes. DVSA roadside checks fine that, and an overloaded steer axle makes the lorry harder to steer and stop.
3. **Space is wasted or stacking is unsafe.** Low drinks pallets can be double-stacked; roll cages and crisps cannot; a 950 kg pallet on top of one rated for 400 kg collapses.

The planner answers: *where does each unit go, what has to stay behind, and is this lorry safe and legal to dispatch?*

## ✨ Features

- **Exact geometry:** integer millimetres throughout, half-open boxes, so touching faces never count as overlap and there are no floating-point edge cases.
- **Extreme-point placement** (the Crainic, Perboli and Tadei heuristic): after each unit is placed, new candidate corners are added and projected down to the surface below and back towards the side wall and the headboard.
- **Handling rules:** "this way up" units (pallets, cages) only turn about the vertical axis; loose cartons may lie on any side. At least 75% of a unit's base must rest on something.
- **Stacking with load paths:** a unit's weight is shared between the units under it by contact area and passed all the way down, so the bottom pallet of a three-high stack carries both units above it. Fragile units and units rated 0 kg carry nothing.
- **Multi-drop rules for a rear-door trailer:** a later drop may never stand between an earlier drop and the doors, or on top of an earlier drop.
- **Axle-load model:** the trailer is a beam on the kingpin and the tri-axle; the kingpin load is shared between the tractor's steer and drive axles by the fifth-wheel position. Checked against UK limits for a 6-axle artic: steer 8 t, drive + mid-lift 19 t, trailer tri-axle 24 t, gross 44 t.
- **Axle balancing:** when the load is short of the doors, the planner slides the whole load rearwards (keeping every relative position, so the drop order still holds) to the point that minimises the worst axle, and tells the loader to restrain the gap at the headboard.
- **Deterministic parallel search:** 48 restarts by default (perturbed orders, three ranking rules) spread over a `std::jthread` pool. Every restart writes to its own slot and the winner is chosen by a total order, so **the plan depends only on the seed, never on the thread count** (a test checks 1 thread against 8).
- **Independent validator:** re-derives every rule from the final coordinates, without the packer's bookkeeping, and is run on every plan in the tests and the CLI.
- **Outputs:** a dispatch report, a loading-sequence CSV for the warehouse, and an SVG with top and side views coloured by drop and an axle-load chart.
- **Two trailer presets:** a 13.6 m curtain-sider and a 13.4 m reefer (heavier, lower, fridge unit at the nose).

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/tlp generate --seed 2026 --drops 5 --fill 0.95 --out manifest.csv
./build/release/tlp plan manifest.csv --svg plan.svg --csv plan.csv
./build/release/tlp bench
```

Or `make demo` and `make bench`. The manifest format is `order_id,sku,description,qty,length_mm,width_mm,height_mm,weight_kg,max_top_load_kg,flags,drop`, with flags `fragile` and `upright`.

## 📟 Example output

Real output of `tlp plan` on the seeded five-drop manifest above (53 units):

```text
Trailer: 13.6 m tri-axle curtain-sider, 6x2 tractor, 44 t gross
Search:  restart 24 won, rule nose-then-floor

Loaded 45 of 53 units, 20225 kg of 29000 kg payload
Volume used 61.9%, floor used 88.5%
Load slid 320 mm towards the doors to balance the axles (restrain the headboard gap)

Drop  units   weight     nearest the doors
   1      7    1900 kg     13600 mm
   2      6    4090 kg     12720 mm
   3     13    5140 kg     10640 mm
   4     10    3400 kg     5480 mm
   5      9    5695 kg     3040 mm

Axle loads (cargo centre of mass 6353 mm from the headboard)
  Tractor steer axle           6883 kg  of   8000 kg   86.0%
  Tractor drive + mid-lift    11939 kg  of  19000 kg   62.8%
  Trailer tri-axle            17003 kg  of  24000 kg   70.8%
  Gross vehicle               35825 kg  of  44000 kg   81.4%
Axles within limits

Left behind (8):
  PF1104-CGE-GMR-2 (drop 1): no feasible position left (space, stacking or drop order)
  ... six roll cages and two half pallets, all for drop 1
Independent check: no violations
Searched 48 restarts on 8 threads in 2.4 ms
```

What it shows: the manifest is too big for one trailer. Because drop 1 is loaded last (nearest the doors), it is drop 1's roll cages that do not fit, and the report says so before the lorry leaves rather than at the shop. The floor is 88.5% covered but the volume only 61.9%, because roll cages and tall pallets cannot carry anything.

### ⏱ Benchmark

`tlp bench` (Release build on this Mac). Each row is a generated route of 79 to 100 units:

| Manifest | Units | Restarts | Threads | Time | Loaded | Volume used | Worst axle |
|---|---:|---:|---:|---:|---:|---:|---:|
| seed 11 | 100 | 1 | 1 | 3.5 ms | 91 | 54.7% | 76.8% |
| seed 11 | 100 | 128 | 1 | 234.7 ms | 91 | 55.5% | 75.9% |
| seed 11 | 100 | 128 | 8 | 47.4 ms | 91 | 55.5% | 75.9% |
| seed 12 | 79 | 1 | 1 | 1.1 ms | 67 | 58.5% | 79.8% |
| seed 12 | 79 | 128 | 8 | 17.4 ms | 68 | 59.6% | 79.3% |
| seed 13 | 88 | 1 | 1 | 0.9 ms | 80 | 65.4% | 80.4% |
| seed 13 | 88 | 16 | 8 | 3.1 ms | 81 | 67.5% | 81.0% |
| seed 13 | 88 | 128 | 8 | 21.4 ms | 83 | 68.7% | 82.5% |

- 8 threads run 128 restarts **4.9 to 6.9 times faster** than 1 thread.
- The search is worth having on awkward loads: on seed 13 it fits **3 more units** (83 against 80) and 3.3 more points of volume than a single greedy pass. On seed 11 it gains volume but no units: the greedy pass was already close to what this heuristic can reach.
- A whole night's 60 trailers at 128 restarts would take about 1.5 seconds.

## 🏗 Project structure

```text
trailer-load-planner/
├── include/tlp/
│   ├── core.hpp        # mm geometry, orientations, Result, SplitMix64
│   ├── model.hpp       # Item, TrailerSpec, axle-load model, balancing shift
│   ├── packer.hpp      # placement rules, Plan, pack_once, plan_load
│   └── io.hpp          # manifest, generator, validator, reports
├── src/
│   ├── model.cpp       # trailer presets, statics, best shift
│   ├── packer.cpp      # extreme points, support, load paths, parallel search
│   ├── manifest.cpp    # CSV parsing with line/column errors
│   ├── generator.cpp   # seeded Pennyfold Stores routes
│   ├── validator.cpp   # independent rule checker
│   └── report.cpp      # text report, plan CSV, SVG
├── apps/main.cpp       # tlp generate | plan | bench
├── tests/              # 47 GoogleTest cases
├── docs/ARCHITECTURE.md
├── docs/load-plan.svg
├── CMakeLists.txt, CMakePresets.json, Makefile, .clang-format
```

## 🎯 Skills demonstrated

- **Algorithm design for an NP-hard problem:** a known heuristic (extreme points) adapted to real handling rules, with a multi-start search and an honest benchmark of what the search adds.
- **Domain modelling:** translating road-haulage rules (axle limits, rear-door unloading, stacking ratings) into code that a transport planner would recognise.
- **Correctness first:** an independent validator that re-checks every plan; exact integer geometry; parameterised tests for every manifest error.
- **Safe concurrency:** a `std::jthread` pool with an atomic work counter, one result slot per task, and determinism that does not depend on scheduling.
- **Modern, warning-free C++20:** RAII, value types, `std::span`, `std::optional`, `[[nodiscard]]`, defaulted comparisons, strict warnings as errors, sanitizers in the test build, a portable RNG so results match on GCC, Clang and Apple clang.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev
```

47 tests (geometry, RNG, axle statics, balancing, packing rules, drop order, determinism across thread counts, manifest parsing and errors, the validator's detection of each fault, reports). The `dev` preset builds with AddressSanitizer and UndefinedBehaviorSanitizer.

## 📄 License

MIT. Pennyfold Stores and its routes are invented; the axle limits are typical UK values for a 6-axle articulated lorry and are not legal advice.
