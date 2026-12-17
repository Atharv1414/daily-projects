# 🌊 Flood Catastrophe Loss Engine

A C++20 catastrophe model for UK flood: it simulates 100,000 possible years of river, surface-water and coastal flooding over an insurer's home and small-business book, turns water depths into claims, applies policy excesses and limits, then runs every year through a quota share and a four-layer excess-of-loss reinsurance tower. The output is what an insurer's board and the PRA ask for: the average annual loss, the 1-in-200 year loss (the Solvency II capital benchmark), and what each reinsurance layer is expected to pay and cost. It ships with Wexmoor Vale, an invented region of three rivers, nine towns and 60,000 policies worth £38bn, and runs 100,000 years in 0.6 s on a laptop, with results that are bit-for-bit identical on 1 thread or 8.

## 🏛 Architecture

```mermaid
flowchart LR
    G[Region generator<br/>grid, towns, defences] --> C[(Event catalogue<br/>2,580 events,<br/>rates from return periods)]
    P[Portfolio CSV<br/>or generated book] --> I[Cell index<br/>CSR]
    C --> E[Engine]
    I --> E
    V[Depth–damage curves<br/>+ Beta uncertainty] --> E
    E -->|each year: Poisson or<br/>clustered count, alias draw| Y[(Year loss table)]
    R[Reinsurance programme<br/>QS + XoL layers,<br/>reinstatements] --> Y
    Y --> M[EP curves, AAL, TVaR,<br/>layer metrics, batch errors]
    W[Work-stealing pool<br/>std::jthread] -.runs.-> E
```

The design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake presets, GoogleTest (parameterised, statistical and determinism tests), AddressSanitizer + UBSan, clang-format, work-stealing thread pool on `std::jthread`

## 🧩 The problem

A regional mutual that insures homes along three rivers has to answer, every renewal:

1. **What does flood cost us in an average year?** That sets the flood part of the premium.
2. **How bad is a 1-in-200 year?** Solvency II capital is held against it, and one bad winter (think Desmond in 2015) can wipe out years of profit.
3. **Is our reinsurance worth what we pay?** Each layer has a price. The question is how often it pays out, how much it takes off the tail, and what happens in a year with two floods once the reinstatements run out.

Spreadsheets with a handful of scenarios can't answer these, because the answer depends on the whole distribution of years: how many floods there are, where they hit, how deep the water gets in each house, and in what order the events come.

## ✨ Features

- **Stochastic event catalogue:** 1,800 river events over 12 reaches (big floods carry on downstream), 540 surface-water events in towns and 240 coastal surges. Each source's rates are set so that events at least as severe as 1-in-T happen exactly 1/T times a year (`rate_i = 1/T_i − 1/T_(i+1)`, tested).
- **Flood defences:** towns are defended to 1-in-50 up to 1-in-200. Below the standard, defences hold. Above it, only the water over the crest gets in, so the depth behind the wall grows with the excess instead of jumping straight to the undefended depth.
- **Vulnerability:** depth–damage curves for buildings and contents by construction (masonry, timber, modern resilient, steel-frame commercial), with salt water worse and surface water milder. Damage is uncertain around each curve: a Beta draw whose spread is widest for shallow water, plus an optional event-wide lognormal factor.
- **Financial terms:** per-claim excess and limit, a quota share, and cat XoL layers with an aggregate limit, reinstatements and pro-rata reinstatement premium. Events are dated within the year, so exhausting a layer happens in the right order.
- **Frequency:** Poisson, or negative binomial (Poisson–gamma) for clustered wet winters, with the same mean.
- **Metrics:** AAL with its Monte Carlo standard error, OEP and AEP curves, TVaR, per-peril AAL, and for each layer the expected loss, attachment and exhaustion probabilities, loss on line and loss ratio. There is also a batch-means error bar on the 1-in-200.
- **Speed and determinism:** a work-stealing pool runs blocks of years. Every year draws from its own counter-derived xoshiro256** stream and writes only its own row, so 1 thread and 8 threads give the same checksum.
- **Inputs:** a portfolio CSV and a programme file, both validated, with errors that name the line. The generated book can be exported.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/catloss summary                       # region, book, catalogue, programme
./build/release/catloss run --years 100000            # EP curves, layers, cost of reinsurance
./build/release/catloss compare --years 100000        # baseline vs uncertainty vs clustering
./build/release/catloss events --top 8                # events that drive the AAL
./build/release/catloss run --programme data/programme.txt   # price an alternative tower
./build/release/catloss bench                         # years per second by thread count
```

Options: `--seed`, `--threads`, `--no-su` (mean damage only), `--sigma` (event-wide damage spread), `--clustered K`, `--portfolio FILE`, `--ylt FILE` (writes the year loss table).

## 📟 Example output

Everything below was copied from running the commands as a release build on an Apple M2 laptop.

### 100,000 years of Wexmoor Vale

```text
100000 years, Poisson frequency, secondary uncertainty on, 8 threads: 0.61 s

Gross (after policy excesses): AAL £13.9m (± £151k standard error)
  return period          OEP          AEP     AEP TVaR
         10 yr      £19.5m      £24.8m      £96.1m
         25 yr      £54.1m      £61.2m     £185.0m
         50 yr     £115.0m     £123.8m     £283.5m
        100 yr     £217.6m     £229.1m     £402.0m
        200 yr     £335.6m     £350.2m     £521.6m
        250 yr     £373.6m     £394.0m     £559.7m
        500 yr     £491.1m     £505.8m     £675.8m

Net of reinsurance: AAL £5.8m (± £39k standard error)
  return period          OEP          AEP     AEP TVaR
         10 yr      £15.0m      £15.7m      £24.8m
         25 yr      £15.0m      £20.5m      £35.7m
         50 yr      £15.0m      £25.5m      £48.8m
        100 yr      £15.0m      £30.6m      £69.6m
        200 yr      £15.0m      £36.3m     £106.5m
        250 yr      £15.0m      £38.7m     £123.7m
        500 yr      £63.2m      £70.0m     £200.5m

Gross AAL by peril:  river £11.4m (82%)  surface water £900k (6%)  coastal £1.6m (11%)

Layers:
  layer           exp. loss    attach   exhaust    premium    reinst.      LoL       LR
  L1 20m xs 15m      £1.4m    10.41%     0.13%     £2.8m     £188k    6.93%      46%
  L2 60m xs 35m      £1.8m     4.76%     0.02%     £3.3m      £98k    3.03%      53%
  L3 150m xs 95m     £1.7m     1.93%     0.00%     £3.3m      £36k    1.10%      50%
  L4 100m xs 245m     £424k     0.60%     0.30%     £1.1m        £0    0.42%      39%

XoL cost: £10.5m upfront + £322k expected reinstatements for £5.3m expected recoveries (margin paid £5.5m a year)

1-in-200 gross OEP over 10 batches: £337.6m ± £7.7m
checksum afce0812074a76ad
```

**Reading it:** gross AAL is £13.9m, about 0.037% of sum insured or £230 a policy. The 1-in-200 aggregate year is £350m gross. After the quota share and the tower it is £36m net, because the tower protects up to £345m of retained loss. That protection isn't free: the mutual pays £10.8m a year for £5.3m of expected recoveries. The £5.5m difference is the price of cutting its 1-in-200 year from £350m to £36m, and it's what the board is actually deciding on.

### What drives the tail? Baseline versus richer models

```text
Analytic AAL from the event loss table (mean damage): £13.9m

model                                     AAL OEP 1-in-100 OEP 1-in-200 AEP 1-in-200 net 1-in-200
mean damage, Poisson (baseline)       £13.8m    £222.9m    £332.2m    £357.2m     £35.5m
+ independent damage spread           £13.8m    £222.2m    £333.3m    £353.7m     £35.7m
+ event-wide damage factor            £13.9m    £217.6m    £335.6m    £350.2m     £36.3m
+ clustered years (k = 2)             £13.9m    £209.3m    £349.8m    £369.1m     £44.9m
```

This turned out differently from what I expected, so it's worth writing up:

- **Damage uncertainty barely moves the portfolio tail.** Drawing each home's damage independently changes the 1-in-200 by under 0.5%. A big flood hits thousands of homes and the draws average out (the law of large numbers). Even an event-wide ±30% damage factor moves it about 1%. At this book's scale the tail comes from the hazard: which towns flood and whether their defences overtop.
- **Clustering matters most, and most of all net of reinsurance.** Keeping the same 7.9 events a year but letting them bunch into wet winters raises the gross 1-in-200 by 3–5%. It raises the net 1-in-200 by 26% (£35.5m to £44.9m), because the second big flood of a season arrives after the reinstatements are used up. A model that assumes Poisson years would under-reserve exactly where the reinsurance stops working.
- **Sanity check:** the simulated AAL (£13.8m mean damage) matches the analytic Σ rate × loss from the event table (£13.9m) within its standard error, and a test checks this on a hand-built world.

### An alternative, leaner tower

`data/programme.txt` halves the quota share and drops the top layer. It saves £2.0m a year of margin (£3.5m against £5.5m), but the net 1-in-200 aggregate goes from £36m to £81m and the net 1-in-500 from £70m to £221m. That's the trade-off, in numbers, for the reinsurance buyer.

### Events behind the average annual loss

```text
Events contributing most to the average annual loss (total £13.9m):
  event peril           source        1-in    insured  ground-up    homes   AAL %
    899 river                5      1985.3   £765.5m   £769.9m     4628    2.8%
   1049 river                6      1783.8   £492.9m   £496.7m     4065    2.0%
    749 river                4      1830.3   £452.1m   £454.7m     2897    1.8%
   1199 river                7      1905.8   £424.0m   £427.1m     3208    1.6%
    849 river                5       159.1   £148.4m   £150.3m     2156    1.5%
    861 river                5       325.7   £319.8m   £322.4m     2732    1.1%
    853 river                5       241.7   £247.4m   £249.7m     2582    1.1%
   1177 river                7       395.3   £166.7m   £168.8m     2214    1.1%
```

Reach 5 is Castlebury, a quarter of the book behind 1-in-100 defences. Its overtopping events dominate the tail. That points to the underwriting question to ask: is the book too concentrated behind a single wall?

### Speed

```text
20000 years with secondary uncertainty, 60000 properties, 2580 events
  threads   seconds      years/s  speed-up   steals           checksum
        1      0.62        32182     1.00x        0   fcac917c393a5f42
        2      0.32        62726     1.95x        0   fcac917c393a5f42
        4      0.17       120282     3.74x        0   fcac917c393a5f42
        8      0.13       157656     4.90x       14   fcac917c393a5f42
```

On 8 threads it runs about 158,000 simulated years a second (4.9× faster than one thread; the M2 has 4 performance and 4 efficiency cores). The checksum is identical at every thread count.

## 🏗 Project structure

```text
flood-cat-loss-engine/
├── include/cat/          # public headers
│   ├── rng.hpp           # xoshiro256** with per-year streams
│   ├── distributions.hpp # Poisson (Knuth/PTRS), gamma, Beta, negative binomial, alias table
│   ├── exposure.hpp      # locations, portfolio CSV, CSR cell index
│   ├── hazard.hpp        # grid, events, footprints, return-period rates, defences
│   ├── region.hpp        # Wexmoor Vale generator
│   ├── vulnerability.hpp # depth–damage curves and secondary uncertainty
│   ├── reinsurance.hpp   # policy terms, XoL layers, reinstatements, programme parser
│   ├── thread_pool.hpp   # work-stealing pool and parallel_for
│   ├── simulation.hpp    # engine, event loss table, year loss table
│   └── metrics.hpp       # EP curves, TVaR, layer metrics, batch errors
├── src/                  # implementations
├── apps/main.cpp         # catloss CLI
├── tests/                # 72 GoogleTest cases
├── data/                 # a 200-property sample CSV and an alternative programme
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Modelling a real domain correctly:** frequency and severity, exceedance curves, OEP versus AEP, reinstatement maths and the order of events within a year, all checked against hand calculations and closed-form results.
- **Concurrency:** a work-stealing thread pool (owner LIFO, thief FIFO, no lost wake-ups, `std::jthread` with `stop_token`, exceptions carried back to the caller), plus a design that makes parallel results bit-identical by construction.
- **Performance engineering:** a CSR cell index instead of per-event scans, a flat footprint array, the O(1) alias method for drawing events, and measured scaling.
- **Statistical testing:** sampler moments, convergence to analytic values within 4 standard errors, and the variance added by clustering, all with fixed seeds so they never flake.
- **Safe, modern C++:** RAII only, `std::span`, `std::latch`, `[[nodiscard]]`, a `Result` type for parse errors, and warnings as errors under `-Wconversion -Wsign-conversion`, clean under ASan and UBSan.
- **Communicating results:** the README makes a case to a reinsurance buyer about cost against tail protection, not just a list of numbers.

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev   # Debug + ASan/UBSan
/tmp/daily-projects-venv/bin/clang-format --dry-run --Werror $(find include src apps tests -name '*.[ch]pp')
```

72 tests cover the samplers, the alias table, CSV and programme parsing (every error path, with line numbers), rates from return periods, defences, damage curves, layer and reinstatement maths, the thread pool (exactly-once, exceptions, stealing, no deadlock over 300 rounds), the engine (hand-checked losses, analytic convergence, determinism across thread counts, net = retained − recoveries every year, clustering variance) and the metrics.

## 📄 License

MIT. Wexmoor Vale, its towns and the mutual are invented. The curves and parameters are illustrative, not calibrated to any real insurer or to Environment Agency data.
