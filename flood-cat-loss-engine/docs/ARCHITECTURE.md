# Architecture

## Components

```mermaid
flowchart TB
    subgraph Inputs
        RG[region.cpp<br/>grid, towns, defences,<br/>portfolio generator]
        CSV[exposure.cpp<br/>portfolio CSV reader]
        PRG[reinsurance.cpp<br/>programme parser]
    end
    subgraph Model
        HZ[hazard.cpp<br/>water level by return period,<br/>defences, footprints]
        CAT[(EventCatalogue<br/>flat footprint array)]
        IDX[CellIndex<br/>CSR: cell → locations]
        VUL[vulnerability.cpp<br/>depth–damage curves,<br/>Beta secondary uncertainty]
    end
    subgraph Simulation
        ENG[Engine::simulate]
        POOL[ThreadPool<br/>work stealing]
        YLT[(YearLossTable<br/>years × layers)]
    end
    MET[metrics.cpp<br/>EP, TVaR, layers,<br/>batch errors]
    CLI[apps/main.cpp]

    RG --> HZ --> CAT
    RG --> IDX
    CSV --> IDX
    CAT --> ENG
    IDX --> ENG
    VUL --> ENG
    PRG --> ENG
    POOL --> ENG
    ENG --> YLT --> MET --> CLI
```

What one simulated year does:

1. `Rng::for_stream(seed, year)`: an independent random stream for this year only.
2. Number of events: Poisson(Λ = Σ rates), or negative binomial with the same mean.
3. Each event is drawn from the alias table (weights = rates) and given a day of the year. Events are then sorted by day.
4. For each event, every footprint cell, and every property in the cell: depth above the floor → mean damage ratio → optional event-wide factor → Beta draw → ground-up loss → excess and limit.
5. The gross event loss goes through the quota share, then each layer in turn, with the year's layer state carried forward (aggregate used, reinstatement premium).
6. The year's row is written: aggregate, maximum occurrence, net, layer recoveries, and gross by peril.

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Reproducibility under parallelism | One RNG stream per year, derived from (seed, year); each task writes only its own rows | A shared RNG behind a lock; per-thread RNGs | A shared RNG serialises the hot path. Per-thread RNGs make results depend on scheduling. Per-year streams give the same checksum on any thread count, which turns parallel bugs into failing tests. |
| Scheduling | Work-stealing pool with per-worker deques (owner LIFO, thieves FIFO) | One global queue; `std::async` per block | Event loss per year varies by orders of magnitude (a quiet year against a Castlebury overtopping), so blocks are uneven. Stealing evens them out without a hot global lock. `std::async` gives no control over the thread count. |
| Chunk size | 128 years per task | 1 year per task; one chunk per thread | 128 keeps per-task overhead under 1% and still leaves hundreds of tasks to balance. |
| Event draws | Vose alias table, O(1) | Binary search on the cumulative rates, O(log n) | The draw is in the innermost per-year loop. The alias table costs one array per event to build, once. |
| Spatial lookup | CSR index from cell to locations, built once | A hash map from cell to vector; scanning every location per event | CSR is two flat arrays: one allocation, cache-friendly, and it answers "who is in this footprint" in time proportional to the answer. |
| Footprint storage | One flat `FootprintCell` array, events hold [begin, end) | `std::vector` inside each event | 2,580 small vectors mean 2,580 allocations and pointer chasing. The flat array is contiguous. |
| Rates | Derived from sorted return periods so exceedance frequency is exactly 1/T | Equal rates per event; rates from the footprint's loss | Per source, the catalogue then reproduces the hazard curve it claims to. This is tested. |
| Defence overtopping | Depth behind the wall = min(open depth, 0.15 + 1.5 × excess over the design level) | Wall fails completely at the standard | Full failure made a 1-in-101 river level flood Castlebury as if it had no wall: the tail was 3× too heavy, and that isn't how overtopping works. |
| Secondary uncertainty | Beta with mean from the curve and a CoV that falls with depth, plus an optional lognormal event factor | Truncated normal; no uncertainty | Beta stays in [0, 1] and is the industry convention. The event factor exists because independent draws diversify away, as the comparison shows. |
| Clustering | Negative binomial (Poisson–gamma) on the yearly count | Copulas between events; a seasonal Markov chain | Same mean, extra variance from one interpretable parameter (k). It's enough to show the effect on reinstatements. |
| Reinstatement premium | Pro rata to amount, capped at the reinstatable limit | Pro rata to time as well | Amount-only is the common cat XoL wording and is easy to check by hand. |
| Error handling | `Result<T>` for input files (errors name the line); exceptions for programmer errors | Exceptions everywhere; `std::expected` | Bad input is expected and should be reported, not thrown. `std::expected` isn't in every libc++ that CI and this Mac use. |

## Performance

On 60,000 properties and 2,580 events (Apple M2, release build): 100,000 years with secondary uncertainty take 0.62 s on 8 threads. Scaling is close to linear up to the 4 performance cores (3.74× on 4 threads), then flattens on the efficiency cores (4.9× on 8). Most of the time goes on Beta draws: four gamma draws per affected property per event.

## Known limitations and next steps

- **Hazard is synthetic.** Levels are a Gumbel-style function of ln T, and depth is level minus ground height. There is no hydraulic routing, no catchment rainfall model, and no correlation between rivers apart from the downstream carry-over.
- **Independent rivers.** A real wet winter floods several rivers at once. The clustering parameter approximates this in the yearly count, but not in space.
- **No inflation or demand surge.** After a big event, repair costs rise. An event-size-dependent factor would add to the tail.
- **Flood Re** (the UK reinsurance pool for high-risk homes) isn't modelled. Ceding the riskiest homes to it would lower the gross tail.
- **Exact Beta sampling dominates runtime.** A pre-tabulated inverse CDF on a grid of means would be 3–5× faster, but slightly approximate.
- **Single-node.** The year loss table for 1M years × 4 layers is about 100 MB. Running beyond that would need streaming metrics (for example P² quantiles) instead of keeping every year.
