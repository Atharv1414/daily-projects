# 🚰 Water Network Burst and Outage Simulator

A C++20 engine that answers the questions a water company asks when a main bursts: who loses water, which valves to shut, and where the burst probably is. It models pressure and flow through every pipe of a town, with its own sparse solver, and agrees with EPANET (the industry's standard engine) to within a quarter of a millimetre of head. It comes with Thornby, an invented town of 15,628 properties and 174 km of main, and also reads EPANET files.

## 🏛 Architecture

```mermaid
flowchart LR
    F[EPANET file or<br/>generated town] --> N[(Network)]
    N --> S[Hydraulic solver<br/>Newton + sparse LDL]
    S --> D[24-hour run<br/>tanks, pumps, bursts]
    S --> I[Shut-off analysis<br/>every valve section]
    S --> L[Burst locator<br/>loggers, probabilities]
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest (parameterised + reference tests against EPANET 2.2), AddressSanitizer + UBSan, clang-format, multithreaded scenario runs

## 🧩 The problem

When a main bursts, the control room has three questions:

1. **Who is affected?** Pressure falls across a whole district, worst on high ground and often far from the burst. A model that assumes every customer still gets full flow is wrong exactly when it matters.
2. **What do we shut?** Crews can only isolate the area between working valves. Some short sections of pipe harm far more people outside the shut area than inside it.
3. **Where is it?** Most bursts are underground and invisible. Pressure loggers give a hint, but ordinary changes in demand move pressures too.

## ✨ Features

- **Hydraulic solver:** Newton's method on heads and flows, pressure-driven demand, leaks, pumps, check valves, pressure-reducing valves and shut-off areas. 1,359 junctions solve in 0.85 ms and 40,000 in 145 ms.
- **Own sparse factorisation:** minimum-degree ordering and a symbolic step done once and reused by every scenario. At 40,000 junctions it is 22 times faster than the same code without the ordering.
- **24-hour simulation:** demand patterns, tank levels, pump controls, a burst that starts and is repaired. Steps stop exactly where a tank fills or a control switches.
- **Shut-off ranking:** works out the area each set of valves isolates, shuts all 1,536 in turn and counts properties inside, cut off, and left with low pressure.
- **Burst locator:** places loggers, then turns their readings into a probability for every junction and a search area that holds the burst about as often as it claims.
- **EPANET files in and out,** with every bad line reported by number. Unsupported features are refused, not guessed.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/wns check data/thornby.inp            # summary of the network
./build/release/wns day --burst F0120 --hole 110      # a burst at 06:00, repaired at 14:00
./build/release/wns outage                            # shut every section in turn
./build/release/wns locate                            # place loggers, find simulated bursts
./build/release/wns bench
```

`data/thornby.inp` also opens in EPANET.

## 📟 Example output

Everything below is copied from running the commands, as a release build on an Apple M2 laptop.

### A burst on High Moor

A 110 mm hole opens at 06:00 in the one district that depends on a pump and a tank. (Rows trimmed.)

```text
 time   demand  supplied  leaking  lowest pressure    below 10 m   tank  pump
          L/s       L/s      L/s                m  properties      m
05:00     47.8      47.8     18.7             25.3             0   3.47  off
06:00     98.2      94.2     83.6            -24.4           930   3.21  off
07:00    129.5     123.8     80.2            -25.8           946   1.61  on
08:00    117.2     112.1     80.5            -25.7           941   0.52  on
13:00     71.1      68.4     84.6            -23.9           930   1.01  on
14:00     68.0      68.0     18.5             23.2             0   0.89  on
17:00     99.4      99.4     18.4             22.7             0   2.12  on
23:00     24.5      24.5     18.8             25.6             0   3.93  off

requested 5818 m3, delivered 5582 m3 (95.94%), leaked 2541 m3 (31.3% of supply)
low pressure 13724 property-hours, pump 324 kWh (GBP 77.72 at 24p), mass balance error 0.000 m3
35 hydraulic steps in 90.1 ms, 0 not converged
```

930 properties lose normal pressure at once. The tank is nearly empty within two hours and takes until late evening to refill, so a second incident that afternoon would find no reserve. With `--fixed-demand`, the older modelling assumption, the same day reports 100% of demand delivered.

Negative pressures mean "dry": the model has no air in it.

### Which pipes matter most

```text
2054 valves split the network into 1536 sections; median 16 properties, largest 117
1536 shut-offs solved at 1.95x demand: 1.11 s on 1 thread, 0.26 s on 8; 0 not converged

section at   valves  main m  inside  cut off  low press.  total  unserved L/s
TM0008            2     151       0     2786           0   2786          21.4
DP0012            2     101      10     2719           0   2729          20.9
EP0116            3     185      18        0        2516   2534           6.8
DP0149            3      76       7        0        2320   2327           5.9
AP0144            4     112      23        0        2066   2089           3.1

94 of 1536 sections harm more properties outside the shut area than inside it
```

(A selection of rows.) The single feeds into each district are expected. The last three are not obvious from a map: shutting 185 m of main at EP0116 takes 18 properties off and leaves every other property connected, but 2,516 of them drop below the 10 m reference level at peak. A connectivity check alone would miss it.

### Finding a burst from pressure loggers

400 random bursts (20 to 75 mm) per row, with demand variation and logger errors the locator has not seen:

| Loggers | Layout | Detected | True burst in the 90% area | Median error | Error if you start at the loudest logger | Main to walk |
|---:|---|---:|---:|---:|---:|---:|
| 12 | planned | 96.8% | 91.0% | 366 m | 618 m | 10.5 km |
| 12 | random | 94.0% | 92.3% | 424 m | 528 m | 8.7 km |
| 24 | planned | 98.0% | 95.4% | 103 m | 434 m | 1.0 km |
| 24 | random | 98.2% | 91.9% | 186 m | 436 m | 2.1 km |
| 48 | planned | 98.0% | 96.2% | 0 m | 326 m | 0.5 km |

Night readings. With 24 planned loggers a crew walks about 1 km of the town's 174 km. With 12 the search area is still 10 km, which says that 12 is too few for six districts. These are bursts made by the same model, so treat them as a best case. Planned layouts are not better at everything: by day, 12 planned loggers detect fewer bursts than 12 random ones (84% against 94%). The reason is in the architecture notes.

### Solver speed

| Junctions | Pipes | Iterations | Solve | Solve without ordering |
|---:|---:|---:|---:|---:|
| 1,025 | 1,596 | 7 | 0.8 ms | 3.1 ms |
| 4,097 | 6,515 | 8 | 5.7 ms | 30.4 ms |
| 16,385 | 26,024 | 8 | 31.9 ms | 416 ms |
| 40,001 | 63,691 | 11 | 145 ms | 3,143 ms |

## 🏗 Project structure

```
water-network-simulator/
├── include/hyd/
│   ├── network.hpp       nodes, links, valves, validation
│   ├── sparse_ldl.hpp    minimum-degree ordering, LDL factorisation
│   ├── solver.hpp        steady-state hydraulics
│   ├── simulation.hpp    24-hour clock, tanks, controls, bursts
│   ├── isolation.hpp     valve sections, outage and seized-valve ranking
│   ├── locator.hpp       signatures, logger placement, burst probabilities
│   ├── inp.hpp           EPANET file reader and writer
│   ├── generator.hpp     the town of Thornby, benchmark grids
│   ├── parallel.hpp      parallel_for with per-thread context
│   └── rng.hpp           random numbers that match on every platform
├── src/                  implementations
├── apps/main.cpp         `wns` command line
├── tests/                GoogleTest cases and EPANET reference results
├── tools/epanet_reference.py   refreshes those results from the real engine
├── data/thornby.inp
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Numerical software that can be trusted:** checked against the industry's reference engine, against formulas by hand, and for conservation of water.
- **Algorithms chosen by measurement:** elimination ordering, fixed-pattern factorisation, and warm starts kept only where they proved faster.
- **Performance with a purpose:** milliseconds per solve turn "what if" into 16,884 scenarios in under 4 seconds.
- **Honest statistics:** the locator's stated confidence is tested. An early version claimed 90% and achieved about 25%; the fix and the reason are written up.
- **Careful C++20:** value types, RAII, `std::span`, no raw ownership in the library, `-Wconversion -Wsign-conversion -Werror`, sanitizers on in every test run, the same results on any number of threads.
- **Domain understanding:** pressure-driven demand, valve sections, the 10 m reference level.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev   # Debug + ASan/UBSan
```

98 tests cover the factorisation against a dense solver, each kind of pipe, pump and valve, pressure-driven demand, junction balance on 15 town and load combinations, two full days against EPANET, 13 kinds of bad input file, tank and control events, valve sections, and the locator's false-alarm rate and coverage.

## 📄 License

MIT. Thornby, its pipes and its customers are invented. EPANET is public-domain software from the US Environmental Protection Agency and is used only to produce reference results.
