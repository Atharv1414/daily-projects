# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Input
        CSV[Manifest CSV] --> Parse[parse_manifest<br/>Result&lt;lines&gt;]
        Gen[generate_manifest<br/>SplitMix64 seed] --> Parse
        Parse --> Expand[expand qty → Items]
    end
    subgraph Search["plan_load (std::jthread pool)"]
        Order[base_order<br/>far drop first, heavy first] --> R0[restart 0..2: each rule]
        Order --> Rn[restart 3..n: perturbed order]
        R0 & Rn --> Pack[pack_once<br/>PackState]
        Pack --> Shift[best_shift<br/>axle balance]
        Shift --> Slot[(results[r])]
        Slot --> Pick[better: total order]
    end
    Expand --> Order
    Pick --> Validate[validate<br/>independent checks]
    Validate --> Out[text report · CSV · SVG]
```

### Layers

| Layer | Files | Responsibility |
|---|---|---|
| Core types | `core.hpp` | Integer-mm geometry, orientations, `Result<T>`, portable RNG |
| Domain | `model.hpp/.cpp` | Items, trailer presets, axle statics, balancing shift |
| Engine | `packer.hpp/.cpp` | One greedy pass (`PackState`) and the parallel multi-start search |
| I/O | `io.hpp`, `manifest.cpp`, `generator.cpp`, `report.cpp` | CSV in and out, synthetic data, reports |
| Assurance | `validator.cpp` | Re-checks every rule from the final coordinates |
| Interface | `apps/main.cpp` | `generate`, `plan`, `bench` |

## The greedy pass

`PackState` keeps the placed boxes, a `std::set<Point>` of extreme points, and, for every placed unit, what it rests on (`supported_by_`) and how much weight rests on it (`carried_`).

For each unit in order, for each allowed orientation and each extreme point, a candidate box is ranked by the restart's rule (for example "smallest x1, then lowest z, then lowest y"). Only a candidate that would beat the current best goes through the feasibility checks, which keeps the pass cheap:

1. inside the trailer;
2. no overlap with any placed box;
3. drop order (seen from the doors, a later drop may not block an earlier one);
4. if off the floor: at least 75% of the base resting on tops at exactly that height, none of them fragile, rated 0 kg, or for an earlier drop;
5. the weight, shared by contact area, passed down every load path without exceeding any rating.

After placing, three new corners are added and each is projected down onto the surface below and towards the left wall, plus one projected towards the headboard. Points inside boxes are discarded.

## Design decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Units | Integer millimetres | `double` metres | Exact comparisons: "top face at exactly this height" is a supported surface. Floating point would need tolerances everywhere and still miss edge cases. |
| Algorithm | Extreme points + multi-start | Exact MILP / constraint programming | Real 3D loading with stacking and drop rules is NP-hard; a MILP for 100 units with these constraints takes minutes to hours. Transport offices need an answer in under a second per trailer. The heuristic is explainable to a loader. |
| | | Genetic algorithm | More tuning knobs, slower, and the benchmark shows most of the gain comes in the first 16 restarts. |
| | | Wall-building / layer heuristics | Good for identical cartons in containers, poor for a mix of pallets, cages and cartons. |
| Search parallelism | Restart-level, one slot per restart, atomic counter | Parallelising inside a pass | Restarts are independent, so there is no shared mutable state at all; scaling is near-linear and there is nothing to lock. |
| Determinism | Choose by `(axles ok, unplaced, -volume, axle ratio, restart index)` | "first to finish wins" | The same manifest and seed always give the same plan, whatever the thread count or machine. Essential for support ("why did last night's lorry look like that?") and for tests. |
| RNG | SplitMix64 written in the header | `std::mt19937` + `std::uniform_int_distribution` | Distributions are implementation-defined, so libstdc++ and libc++ produce different numbers from the same seed. Plans would differ between CI (Linux) and a Mac. |
| Axle balance | Slide the whole load after packing | Make each placement axle-aware | A uniform slide keeps every relative position, so drop order and stacking stay valid, and axle loads are linear in the shift, so the best shift is found exactly by a 10 mm scan. Axle-aware placement would couple every decision to every other and make the greedy pass much slower. |
| Stack loads | Share weight by contact area, recurse down | Treat each stack as one column | Mixed pallets bridge two units below; area sharing is the standard engineering approximation and still conservative enough. |
| Validation | Separate validator re-derives everything | Trust the packer's bookkeeping | The packer is optimised (pruning, incremental state); a separate O(n²) checker catches bookkeeping bugs. Every test plan goes through it. |
| Error handling | `Result<T>` with line/column messages | Exceptions in the parser | A bad manifest line is an expected event for a warehouse export, not an exceptional one. The CLI still uses exceptions at the top level for I/O failures. |

## Known limitations

- **It is a heuristic.** It does not prove a plan optimal; the benchmark shows the search sometimes cannot fit units that a person might squeeze in.
- **Axle balance is done after packing.** If sliding cannot fix an overload (for example a heavy load on a short trailer), the plan is flagged "do not dispatch" rather than repacked with a different layout.
- **Rigid model of the vehicle:** fixed tare and positions per preset, no fuel load, no sliding fifth wheel or sliding bogie, which real operators use to balance axles.
- **Simple stability model:** 75% base support; no centre-of-gravity height, no lateral balance check between the left and right of the trailer, no load-restraint (strapping) plan beyond flagging a headboard gap.
- **Rear-door unloading only:** curtain-siders can also be unloaded from the side by forklift, which would relax the drop-order rule.
- **The CSV parser** does not handle quoted fields; it rejects them with a clear message.

## Next steps

1. Side-unload mode for curtain-siders, with a per-drop "side access" rule.
2. Left/right weight balance and centre-of-gravity height checks.
3. A repair step that, when an axle is over, swaps heavy units between rows and re-runs the shift.
4. Multi-trailer planning: split a night's orders across the fleet, then pack each trailer.
5. Google Benchmark micro-benchmarks for the feasibility checks, and a spatial grid to replace the linear overlap scan for loads of thousands of small cartons.
