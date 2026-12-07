# Architecture

## Overview

```mermaid
flowchart TB
    subgraph Api[SmartCharging.Api]
        EP[Minimal API endpoints] --> AUTH[ApiKeyHandler + role policies]
        EP --> ERR[ErrorHandler → RFC 9457 problem details]
    end
    subgraph App[SmartCharging.Application]
        SS[SessionService]
        PS[PlanningService]
        RR[ReplanRequests<br/>Channel + pending set]
        RW[ReplanWorker<br/>BackgroundService]
        ST[ChargingStore]
        DBM[Database<br/>migrations, pragmas]
    end
    subgraph Dom[SmartCharging.Domain]
        PP[PlanningProblem]
        STR[Strategies]
        MCF[MinCostFlow]
        VAL[ScheduleValidator]
        REP[ScheduleReport]
        MK[SyntheticMarket + Headroom]
    end
    EP --> SS & PS
    SS --> ST
    SS --> RR --> RW --> PS
    PS --> ST
    PS --> PP --> STR --> MCF
    PS --> VAL & REP
    PS --> MK
    ST --> DBM --> SQL[(SQLite WAL)]
```

### Planning flow

1. `PlanningService.BuildProblemAsync` snaps "now" to the current half-hour settlement period and builds a horizon of `HorizonSlots` slots.
2. Headroom per slot = connection capacity (or a flex event's cap, whichever is lower) minus forecast base load.
3. Each active session becomes a `SessionDemand`: first whole slot after plug-in, last whole slot before departure, energy still needed (requested minus metered), floor, maximum rate (vehicle and charger), priority.
4. The strategy returns a `Schedule` (watt-hours per session per slot).
5. `ScheduleValidator` checks every rule. A safe plan is stored as a new immutable version with its non-zero setpoints; an unsafe one is refused.
6. Chargers poll `GET /chargers/{id}/setpoint` for the current slot's limit.

### The optimiser as a flow network

```mermaid
flowchart LR
    S((source)) -- "floor Wh, cost −floor bonus(priority)" --> A[session i]
    S -- "top-up Wh, cost −top-up bonus(priority)" --> A
    A -- "max Wh per slot, cost price+carbon (t in window)" --> FT[feeder f, slot t]
    FT -- "feeder limit Wh" --> T[slot t]
    T -- "site headroom Wh" --> K((sink))
```

A max flow is the most energy that can physically be delivered. Among max flows, the bonuses (50 million cost units apart, far above any price spread) decide **who** gets it: floors first, then fleet before staff before visitors. Only then do price and carbon decide **when**. A one-unit-per-slot tie-break makes equal-price choices deterministic (earlier first).

Because every capacity and cost is an integer, the solution is exact and identical on every machine.

## Key design decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Exact optimiser | Min-cost flow written by hand | A general LP/MILP solver package | The problem is a network flow, so it needs no solver dependency, runs in milliseconds and is exact in integers. A MILP would be needed only for non-convex rules (see limitations). |
| Shortest paths | Bellman-Ford once, then Dijkstra with Johnson potentials | SPFA on every augmentation | Bonus arcs have negative costs; potentials keep reduced costs non-negative so each augmentation is Dijkstra. |
| Priority handling | Bonus costs on two arcs per session | Lexicographic multi-pass optimisation | One solve instead of several; ordering is guaranteed while the bonus gap exceeds the price range (50 million vs a £50/kWh spike = 5 million). |
| Default strategy | `optimal` | `least-laxity` | Benchmarks show the heuristic is within 0.2% here, but the optimiser is fast enough (≤ 0.13 s for 375 sessions) and is correct by construction on awkward cases (see the stranding test). The heuristic stays available per request. |
| Re-plan trigger | Coalescing channel with debounce | Re-plan inside each request; fixed timer | Meter values arrive in bursts. Coalescing turns a burst into one plan and keeps request latency low; a timer would re-plan when nothing changed. |
| Plan safety | Validate before publishing; fallback limit for stale/no plan | Trust the strategy | A bug in a strategy must never trip a breaker. The fallback (feeder limit ÷ chargers on the feeder) is safe without any plan. |
| Double-booking | Partial unique index on active sessions per charger | Check-then-insert in code | The database enforces it atomically, even with concurrent requests. |
| Persistence | Microsoft.Data.Sqlite with hand-written SQL and embedded migrations | EF Core | Small schema, SQL-level guards (triggers, partial index) are the point, and there is no ORM change tracking to reason about. |
| Times | ISO-8601 UTC text, half-hour settlement periods | Local time | UK clock changes would create 23- and 25-hour days; all planning is in UTC and only the synthetic tariff shape uses London time. |
| Auth | Hashed API keys with roles | JWT | Chargers and back-office systems are machine clients; keys are simpler to rotate and nothing user-facing needs tokens. |

## Testing strategy

- **Optimiser:** hand-computed networks, negative costs, a case that needs reverse edges, negative-cycle detection.
- **Water-filling:** worked examples plus 500 randomised cases checking caps, budget and max-min fairness.
- **Strategies:** no safe strategy breaks a limit on any of 12 seeded busy days with flex events; optimal never delivers less or pays more than the heuristics; constructed cases for cheapest slots, negative prices, carbon tie-breaks, floors before top-ups, fleet before visitors, feeder limits and empty windows.
- **Services:** conflicts, validation, idempotent and monotonic meter values, database triggers, plan versioning on remaining energy, setpoint fallbacks, flex events, coalescing.
- **API:** 401/403 by role, a full plug-in → plan → setpoint → meter → stop flow, a flex cap respected in the published plan, problem-details errors, the background worker publishing a plan, OpenAPI and health.

## Known limitations and next steps

- **Minimum charging current:** AC chargers cannot run below about 6 A (1.4 kW per phase). That makes the problem non-convex; the flow model can return a smaller setpoint. Next step: a post-pass that rounds sub-minimum allocations to zero or the minimum and re-solves.
- **Phase balance** on three-phase boards is not modelled.
- **Forecasts are synthetic.** Tariff, carbon and base load come from seeded generators; production would read the supplier's day-ahead prices, the national carbon intensity forecast and the site's own meter.
- **Departure times are taken on trust.** Real drivers leave early; a next step is learning per-driver departure distributions and planning against a pessimistic quantile.
- **Single process:** the plan gate and re-plan queue are in memory. Several API instances would need a distributed lock (or a single planner instance) and a shared queue.
- **OCPP itself is out of scope.** The API exposes the limit a charge-point backend would turn into an OCPP `SetChargingProfile`.
