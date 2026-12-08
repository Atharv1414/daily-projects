# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Input
        GEN[generate_day<br/>seeded, portable RNG]
        CSV[read_stops_csv<br/>file:line errors]
    end
    GEN & CSV --> INST[Instance::create<br/>validate all, build matrices,<br/>arc costs in pence, k-NN lists]
    INST --> CON[construct.cpp<br/>nearest neighbour, Clarke-Wright]
    CON --> LS[local_search.cpp<br/>granular first-improvement]
    LS --> PAR[solver.cpp<br/>solve_parallel]
    PAR --> W1[run_alns seed s] & W2[run_alns seed s+1] & WN[run_alns seed s+n-1]
    subgraph ALNS iteration
        D[destroy: random / worst /<br/>related / route] --> R[repair: greedy / regret-2 /<br/>regret-3 / noisy]
        R --> ACC{SA acceptance}
        ACC -->|new best| POL[local search polish]
        ACC --> WT[adaptive weights<br/>every 100 iterations]
    end
    W1 -.-> D
    W1 & W2 & WN --> BEST[lowest cost, lowest worker on ties]
    BEST --> CHK[check_solution<br/>re-simulates from scratch]
    CHK --> OUT[KPIs, manifests, routes.csv, SVG]
```

Node 0 is the depot; customers are 1..n. A `Solution` is a list of customer sequences (one per van used) plus an unassigned list. The objective is

```
van day rate × vans used + Σ arc cost of every leg + £1,000 × unassigned customers
```

where the arc cost of a leg is its distance cost plus the driver's pay for the driving time. Doorstep time is paid too but is the same in every plan, so it is added to the reported day cost and left out of the objective.

## Key decisions and trade-offs

### Integer time and money
All times are `int32` seconds and all money is `int64` pence, rounded once per leg when the cost matrix is built. Sums are exact, so the O(1) move deltas can be compared with full recomputation for equality, and the same plan has the same cost on every platform. *Rejected:* doubles, which make "is this move improving?" depend on rounding and make determinism tests flaky.

### Waiting time is not costed
Drivers are paid for driving and doorstep time; waiting outside a closed window is reported (16.8 hours across 13 vans in the demo) but not priced. This keeps the objective **edge-additive**: the change in cost of any move depends only on the edges it adds and removes, which is what makes O(1) move pricing possible. *Trade-off:* a plan with lots of waiting can look as good as a tighter one. Pricing duration exactly would need route-level time propagation for every candidate move. In practice vans leave as late as their first window allows, and slack is often used for breaks.

### O(1) insertion feasibility (forward time slack)
For each route, `Schedule` stores the earliest start at each stop and the latest start that keeps every later stop on time, computed backwards from the end of the shift: `latest[k] = min(due[k], latest[k+1] − travel(k, k+1) − service[k])`. Inserting u between a and b is feasible if the load fits, u starts before its window closes, and the pushed-back start at b is no later than `latest[b]`. Because vans may wait, this test is exact, not an approximation, and a property test checks it against full re-simulation for every customer and position on hundreds of random routes. *Rejected:* re-simulating the route for every candidate insertion (O(route length) each, about 30 times slower at 30 stops a route).

### Granular neighbourhoods
Local search only tries moves that put a customer next to one of its 15 nearest neighbours (25 are stored). Long edges almost never appear in good plans, so this keeps passes to O(n·k) instead of O(n²) with little loss. *Trade-off:* a move that would help but links distant customers is never tried by local search; ALNS can still find it through destroy and repair.

### Price first, verify second
Each local-search move is priced in O(1) from the arc matrix. Only moves that look improving are built as candidate routes, re-simulated for capacity and windows, and re-priced exactly; the exact price is what decides. On symmetric instances the two prices agree; on asymmetric matrices (allowed via `Instance::from_matrices`) the 2-opt estimate ignores reversed inner legs, and the exact re-pricing keeps that from ever accepting a worse plan.

### Cached insertion tables in repair
Greedy and regret insertion need the best position of every unassigned customer in every route. The engine keeps that table and, after an insertion, recomputes only the column of the route that changed (plus a new column when a van is opened). Repairing 50 customers into 13 routes becomes roughly 50 × 13 × 30 checks up front plus 50 × 50 × 30 updates, instead of recomputing the full table after each insertion.

### ALNS rather than a genetic algorithm or a MIP
State-of-the-art VRPTW results come from hybrid genetic search, but ALNS is simpler to explain, has few parameters, and its operator statistics are a useful diagnostic (the demo shows regret insertion producing 15 of 17 new best plans). A mixed-integer model solved with a commercial solver would give bounds and optimality gaps, but not for 400 stops in seconds, and would add a large dependency. The exact solver in this project is deliberately tiny and exists to test the heuristics.

### Independent multi-start instead of shared-state parallel search
Workers share nothing mutable: each runs its own ALNS from the same start with its own seed, and the cheapest plan wins (ties to the lowest worker). That makes results reproducible for a seed whatever the thread timing, and avoids locks in the hot loop. *Trade-off:* workers do not learn from each other's best plans; periodically sharing the global best would find good plans sooner but makes runs depend on timing. The benchmark shows why multi-start still helps: seeds end up to 3.8% apart.

A note on `std::jthread`: its destructor requests stop on its own token before joining. An early version passed each worker's own token into the search, so the pool stopped every worker as soon as it went out of scope (2 iterations instead of 600). The `Parallel` test caught it; the workers now use only the caller's token.

### Portable random numbers
The standard library's distributions are implementation-defined, so the same seed gives different values with libstdc++ (Linux CI) and libc++ (macOS). The project uses xoshiro256** seeded by SplitMix64 with rejection sampling for bounded integers, so generated days and search paths are identical everywhere (Box-Muller normals use `log`/`cos`, whose last bits can differ between maths libraries; tests do not depend on exact coordinates).

### Errors
Input problems are user errors, not exceptions: `Instance::create` and the CSV readers return `Result<T>` with every problem listed at once (with `file:line` for CSV rows). Unservable customers are not errors; they stay unassigned at a penalty and are reported.

## Testing strategy

| Layer | What is checked |
|---|---|
| Primitives | time parsing and formatting, money formatting, `Result`, RNG reproducibility and ranges |
| Instance | every validation rule, matrix symmetry and zero diagonal, circuity, neighbour lists sorted and complete |
| Routes | hand-worked timings, waiting, lateness, overload and overtime; O(1) insertion vs full simulation (property test) |
| Checker | duplicates, unknown ids, missing customers, closed windows, too many vans, penalties |
| Construction | complete valid plans, fleet limits, unreachable customers left unassigned, insertion engines from nothing |
| Search | local search never worsens, untangles crossings, removes vans; destroy keeps every customer; ALNS improves, is deterministic, respects stop requests and time limits |
| Oracle | ALNS reaches the exact optimum on 8 random 7-customer instances |
| I/O | CSV round trips with quoting, line-numbered errors, plan round trip and independent check |

All tests run under AddressSanitizer and UndefinedBehaviorSanitizer in the `dev` preset, and on GCC and Clang in CI.

## Known limitations and next steps

- **One depot, identical vans, one trip each.** Mixed fleets (electric vans with range limits, 7.5-tonne lorries) and reloading at the depot are natural extensions of `Fleet` and `Schedule`.
- **Static travel times.** No rush-hour profile; time-dependent travel would break the simple slack formula and needs piecewise-linear arrival functions.
- **No driver breaks.** GB domestic drivers' hours rules would add break scheduling as another resource in `Schedule`.
- **No lower bound for large instances.** The capacity floor proves the van count is optimal in the demo, but the kilometre gap to the true optimum is unknown. A column-generation bound or benchmarks on public instance sets would quantify it.
- **Waiting is free** (see above). Adding a duration term would need route-level move evaluation.
- **Clarke-Wright ignores van costs under tight windows**, which is why it opens 16 vans. A savings variant that also tries reversed routes, or a sweep heuristic, would give ALNS a better start.
