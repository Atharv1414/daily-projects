# Architecture: Kestrelview+ Ad Decision Server

## Components

```mermaid
flowchart LR
    P[Player app] -- POST /v1/decisions --> API
    P -- POST /v1/beacons --> API
    T[Ad ops trafficker] -- line items, preview with trace --> API
    V[Sales dashboard] -- GET /v1/reports/delivery --> API

    subgraph API[ASP.NET Core minimal API]
        DS[DecisionService<br/>validation, request replay cache]
        BS[BeaconService]
        LS[LineItemService<br/>validation, If-Match versions]
        RS[ReportService]
    end

    subgraph Engine[Domain: DecisionEngine]
        PO[Policy<br/>HFSS watershed, protected audiences, targeting]
        FQ[FrequencyStore<br/>caps + hourly ad load]
        LG[BudgetLedger<br/>reserve / confirm / expire]
        PC[PacingController<br/>traffic curve]
        SP[ShadowPricer<br/>sell-through forecast]
        KS[KnapsackPodAssembler]
    end

    DS --> Engine
    DS -- DecisionWrite --> Q[(Bounded Channel)]
    BS -- BeaconBatch --> Q
    Q --> W[WriterWorker<br/>single SQLite writer] --> DB[(SQLite: line_items, decisions,<br/>decision_slots, impressions)]
    W -- confirm --> LG
    SW[SweeperWorker] -- release expired, evict households --> Engine
    LS --> DB
    RS --> DB
```

One request runs this pipeline, entirely in memory:

1. **Ad-load cap.** Shrink the break to what is left of the household's 12 minutes per rolling hour.
2. **Filter** every line item: flight, policy (HFSS 05:30 to 21:00 UK time; alcohol, gambling and HFSS never around children's or U/PG content), targeting (region, device, genre, position, daypart), frequency cap, budget room, pacing. Each line gets exactly one recorded reason.
3. **Price** survivors: CPM × pacing boost per 30-second equivalent, minus a shadow price when the line's budget is scarce.
4. **Assemble** the break with an exact multiple-choice knapsack.
5. **Reserve** one impression per slot in the ledger, then record the break against the household.

The decision is queued for the database writer and returned straight away; nothing on the request path waits for disk.

## Key decisions and trade-offs

| Decision | Chosen | Rejected, and why |
|---|---|---|
| Pod assembly | Multiple-choice knapsack DP over (category group, seconds in 5" units, slots), exact; branch on advertiser clashes | Greedy by price (the baseline: strands seconds; measured below); ILP solver (a dependency and milliseconds of latency for a problem with ~20 candidates) |
| Objective | Tier weight dominates, then paced price, both per 30" equivalent, minus shadow price | Per-slot tier weight: the first version did this and the optimiser crammed in short spots (more slots, less money) |
| Scarce budgets | Shadow price = scarcity × best spot price, from an online sell-through forecast | Pure per-break optimum: measured **3.4% less revenue than greedy** because it spends capped impressions on cheap 10" spots. Offline LP over the week's forecast: better in theory, needs a forecast service |
| Budget accounting | Two-phase: reserve at decision, confirm on beacon, release on expiry | Count at decision (over-counts abandoned breaks, 8% of them in the simulation); count at beacon (races let a line overshoot its cap) |
| Late beacons | Count as delivered, flag `late`, accept slight over-delivery | Drop them: the ad really played and billing would be wrong |
| Frequency | Counted at decision time | At beacon time: kinder to budgets, but a dropped break would let the same ad be re-served instantly |
| Persistence | One bounded `Channel` feeding one writer | Write per request (SQLite write contention); two channels (a beacon could overtake its decision and break the foreign key) |
| Book updates | Immutable array swapped atomically | Locks on every read on the hot path |
| Retried requests | Request id → original decision for 10 minutes | Unique index only: the retry would get a 409 instead of its break |
| Throttling | Stable FNV-1a + splitmix hash of (request, line) | `Random`: replays and tests would differ run to run |

## Measured (seeded week, 200,000 breaks, `adsim simulate`)

| | greedy | knapsack per break | knapsack + shadow prices |
|---|---:|---:|---:|
| Revenue | £8,066.89 | £7,791.98 | **£8,367.79** |
| Paid fill | 69.3% | 65.0% | **74.3%** |
| Guaranteed delivery | 100% | 100% | 100% |
| Audit problems / cap breaches | 0 / 0 | 0 / 0 | 0 / 0 |

Single-threaded throughput: about 63,000 to 67,000 decisions per second over 21 line items (p99 under 30 µs).

## Limitations and next steps

- Ledger and household history live in one process. Running several API nodes needs a shared counter store (Redis with Lua scripts, or budget sharding per node with periodic rebalancing).
- The traffic curve is fixed. A real system would learn it per region and day of week, and the shadow price would come from a forecast rather than "eligible so far ÷ traffic so far", which is noisy in the first hours of a flight.
- The DST hour is approximated: the traffic position function uses UK local time and does not model the repeated or skipped hour.
- Trafficker previews consume real budget; a production preview would run against a copy of the ledger.
- No VAST/VMAP output: the API returns a simple JSON pod. Creative QA, clash codes beyond category, and pod position pricing are out of scope.
