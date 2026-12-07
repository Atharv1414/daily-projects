# 🔌 EV Smart-Charging Scheduler

A back-end service that decides **how much power every electric vehicle at a depot gets, every half hour**. It keeps the site under its grid connection and each distribution board under its fuse, makes sure fleet vans leave full, follows a half-hourly UK tariff and grid carbon intensity, and obeys "turn-down" requests from the local network operator. Four strategies are compared on the same synthetic data, from no control at all up to an exact optimiser written as a **min-cost flow**. Chargers report meter values and read their current limit over a small ASP.NET Core API, and a background worker re-plans whenever something changes.

## 🏛 Architecture

```mermaid
flowchart LR
    CP[Charge-point backend] -- plug-in / meter values / unplug --> API[ASP.NET Core minimal API<br/>API-key auth + role policies]
    OP[Depot operator] -- flex events / plan / compare --> API
    API --> SS[SessionService<br/>validation, idempotency]
    API --> PS[PlanningService]
    SS -- request re-plan --> Q[ReplanRequests<br/>coalescing Channel]
    Q --> W[ReplanWorker<br/>BackgroundService, debounce, retries]
    W --> PS
    PS --> D[Domain: strategies<br/>uncontrolled · equal-share · least-laxity · optimal min-cost flow]
    PS --> V[ScheduleValidator<br/>refuses unsafe plans]
    SS & PS --> DB[(SQLite, WAL<br/>versioned migrations, triggers)]
    CP -- GET setpoint --> API
```

More detail, including the trade-offs, in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs + OpenAPI, `System.Threading.Channels`, `BackgroundService`, Microsoft.Data.Sqlite (WAL, migrations, triggers, partial unique index), xUnit + `WebApplicationFactory`

## 🧩 The problem

Calderbrook Depot (fictional) is a council depot with **14 electric vans**, **12 staff chargers** and **4 public rapid chargers** behind a single **250 kW** supply. The building itself already uses up to 70 kW in working hours. If every car charged flat out the moment it plugged in, the depot would blow its fuses, pay peak prices from 4 to 7pm and miss the payments the network operator offers for cutting demand at peak. Buying a bigger connection costs tens of thousands of pounds and takes months.

The questions: **how should power be shared out each half hour so the vans always leave full, nobody exceeds a limit, and the bill and carbon come down?** And is an exact optimiser worth it, or is a simple rule good enough?

## ✨ Features

- **Four strategies on one interface** (`IChargingStrategy`):
  - `uncontrolled`: every car at full power from plug-in (shows the problem);
  - `equal-share`: what most commercial "dynamic load management" does: charge now, share the limits fairly by **max-min water-filling**, first across the site, then clipping any feeder that overflows and giving its spare back;
  - `least-laxity`: a fast heuristic: fleet before staff before visitors, tightest deadline first, each car placed in the cheapest free slots;
  - `optimal`: the exact optimum as a **min-cost max-flow** (source → session → feeder × slot → slot → sink), solved by successive shortest paths with Johnson potentials (Bellman-Ford once, then Dijkstra), in whole watt-hours so results are exact and repeatable.
- **Load-management tree:** grid connection limit minus forecast base load, then per-feeder limits, then each car's own maximum rate (minimum of the vehicle and the charger).
- **Priorities and floors:** each session has a "floor" (energy it must have, all of it for fleet vans) and a top-up. Bonus costs on two source arcs per session make the optimiser serve every floor before any top-up, and fleet before staff before visitors, then minimise **tariff + a shadow carbon price**.
- **Network flexibility events:** the operator posts "keep import under 120 kW from 16:00 to 18:00"; the plan is rebuilt under the cap and the turned-down energy is reported.
- **Safety first:** every plan is checked by `ScheduleValidator` before it is published; an unsafe plan is refused and the last good one stays live. A charger asking for its limit with **no plan or a stale plan falls back to an equal share of its feeder**, so a crashed planner can never trip a breaker.
- **Charger messages done properly:** idempotent meter values (same message id = no-op, same id with different numbers = 409), meters may not run backwards in time order (late but consistent readings are accepted), a **partial unique index** stops two active sessions on one charger even under a race, and triggers freeze completed sessions and make plans immutable.
- **Coalescing background re-planner:** plug-ins, meter values and flex events request a re-plan; a burst for the same site becomes one queued item on a `Channel`, with a short debounce and retries with back-off.
- **API-key auth with roles** (SHA-256 hashed keys, constant-time compare): `chargepoint`, `operator`, `viewer`; RFC 9457 problem details for every error; OpenAPI document and health check.
- **CLI** for 28-day simulations and planner benchmarks.

## 🚀 Quick start

```bash
cd ev-smart-charging
dotnet test -c Release                                   # 71 tests
dotnet run --project src/SmartCharging.Cli -c Release -- simulate --days 28
dotnet run --project src/SmartCharging.Cli -c Release -- simulate --days 28 --busy 2.5 --flex
dotnet run --project src/SmartCharging.Cli -c Release -- bench
dotnet run --project src/SmartCharging.Api -c Release    # http://localhost:5080, OpenAPI at /openapi/v1.json
```

Development API keys (hashes in `appsettings.json`, never use them for real): `dev-operator-key`, `dev-chargepoint-key`, `dev-viewer-key`.

```bash
curl -X POST localhost:5080/sessions -H "X-Api-Key: dev-chargepoint-key" -H "Content-Type: application/json" \
  -d '{"sessionId":"van-07","chargerId":"F07","vehicleRef":"CB77 VAN","priority":"Fleet","departsAt":"2026-12-07T23:00:00Z","requestedKwh":48,"vehicleMaxKw":22}'
curl -X POST "localhost:5080/sites/calderbrook/plans?strategy=optimal" -H "X-Api-Key: dev-operator-key"
curl localhost:5080/chargers/F07/setpoint -H "X-Api-Key: dev-chargepoint-key"
```

## 📊 Key insights

Real output of `simulate` over 28 synthetic days (1,307 charging sessions; Apple M2, Release build):

| Strategy | Delivered MWh | Unmet kWh | Cost £ | p/kWh | CO2 t | Peak kW | Limit breaches | Fleet full % | Floors met % | ms/plan |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| uncontrolled | 37.65 | 7907 | 9,455 | 25.11 | 5.82 | 275 | 326 | 100.0 | 81.8 | 0.1 |
| equal-share | 37.62 | 7935 | 9,098 | 24.19 | 5.64 | 220 | 0 | 100.0 | 81.6 | 0.8 |
| least-laxity | 37.62 | 7938 | 5,379 | 14.30 | 5.06 | 198 | 0 | 100.0 | 81.8 | 0.4 |
| optimal | 37.62 | 7930 | 5,368 | 14.27 | 5.06 | 198 | 0 | 100.0 | 81.8 | 10.6 |

With a network turn-down every evening (16:30 to 18:30, import capped at 120 kW, paid at £600/MWh) and visitor demand pushed up 2.5 times (the four rapid bays saturate, so sessions only rise to 1,345):

| Strategy | Delivered MWh | Cost £ | p/kWh | Limit breaches | Fleet full % | Flex payment £ |
|---|---:|---:|---:|---:|---:|---:|
| uncontrolled | 37.87 | 9,534 | 25.18 | 400 | 100.0 | 0 |
| equal-share | 37.72 | 8,842 | 23.44 | 0 | 100.0 | 1,368 |
| least-laxity | 37.84 | 5,458 | 14.42 | 0 | 100.0 | 3,279 |
| optimal | 37.84 | 5,447 | 14.39 | 0 | 100.0 | 3,279 |

What this says:

1. **Smart charging roughly halves the energy bill:** £9,455 to £5,368 over four weeks (−43%), about **£53,000 a year** at this depot, and cuts carbon by 13%, while still delivering 99.9% of the energy and every van leaves full.
2. **Uncontrolled charging breaks a limit in 326 half-hours a month**, peaking at 275 kW on a 250 kW supply. Every controlled strategy has **zero breaches**.
3. **The usual "equal share" load management keeps the site safe but saves only 4%**, because it is blind to price: it still charges in the 4–7pm peak.
4. **Unmet energy is mostly physics, not the planner.** Even uncontrolled charging leaves 7.9 MWh unmet: visitors who ask for 40 kWh in a 30-minute stay. The controlled strategies are within 31 kWh of that ceiling.
5. **The exact optimiser beats the heuristic by only 0.2% here.** On this site the simple least-laxity rule is nearly optimal and 30 to 220 times faster. The optimiser is still worth keeping as the reference: it proves the heuristic is close, and the test suite has a case where the heuristic strands energy that the optimiser delivers. A fair, honest result.

Planner timings (`bench`, median of 7 runs, Apple M2):

| Sessions | Slots | least-laxity ms | optimal ms | optimal augmentations | optimal saving vs least-laxity |
|---:|---:|---:|---:|---:|---:|
| 48 | 60 | 0.19 | 13.75 | 256 | 0.2% |
| 87 | 60 | 0.34 | 31.07 | 551 | 0.2% |
| 171 | 60 | 1.11 | 31.04 | 1104 | 0.2% |
| 171 | 120 | 0.28 | 30.62 | 1104 | 0.2% |
| 375 | 120 | 0.60 | 132.13 | 2349 | 0.2% |

Even 375 sessions over a 60-hour horizon plan in about 0.13 s, well inside a half-hour cycle.

## 📟 Example output

Real responses from the running API (times in UTC):

```text
POST /sessions/van-07/meter-values  {"messageId":"mv-1", ..., "energyKwh":1.2}
{"duplicate":false,"deliveredKwh":1.2}
POST (same message again)
{"duplicate":true,"deliveredKwh":1.2}
POST (same message id, energyKwh 1.5)
{"title":"Conflict","status":409,"detail":"Message 'mv-1' was already used for a different reading."}

POST /sites/calderbrook/flex-events
{"id":"dno-0412","from":"2026-12-07T16:00:00+00:00","to":"2026-12-07T18:00:00+00:00","importCapKw":120,"poundsPerMwh":600}

GET /sites/calderbrook/plans/latest   (plug-in, meter value and flex event merged into one background re-plan)
version 1 optimal elapsedMs 11.81
{'deliveredKwh': 46.8, 'unmetKwh': 0, 'costPounds': 7.19, 'averagePencePerKwh': 15.36, 'carbonKg': 4.6,
 'peakSiteKw': 22, 'capacityBreaches': 0, 'fleetFullyChargedPercent': 100, 'floorsMetPercent': 100}

GET /sites/calderbrook/compare        strategy, £, p/kWh, peak kW
uncontrolled 9.61 20.54 22
equal-share  9.61 20.54 22
least-laxity 7.19 15.36 22
optimal      7.19 15.36 22

POST /sessions  (second car on charger F07)
{"title":"Conflict","status":409,"detail":"Charger 'F07' already has an active session, or session 'ses-652fd055060c' exists."}
```

## 🏗 Project structure

```text
ev-smart-charging/
├── SmartCharging.slnx, Directory.Build.props, global.json, .editorconfig
├── src/
│   ├── SmartCharging.Domain/        # pure logic, no I/O
│   │   ├── Model.cs                 # site tree, session demand, planning problem, schedule, slot maths
│   │   ├── MinCostFlow.cs           # successive shortest paths with potentials
│   │   ├── Strategies.cs            # uncontrolled, equal-share, least-laxity, optimal; water-filling
│   │   ├── Metrics.cs               # validator and report (cost, carbon, peak, breaches, floors, flex)
│   │   ├── Market.cs                # synthetic UK tariff, carbon, base load; flex events and headroom
│   │   └── Scenario.cs              # Calderbrook Depot and its seeded daily sessions
│   ├── SmartCharging.Application/   # persistence, services, background worker
│   │   ├── Persistence/             # migration runner, ChargingStore, V001/V002 SQL
│   │   └── Services/                # SessionService, PlanningService, ReplanWorker
│   ├── SmartCharging.Api/           # minimal API endpoints, API-key auth, problem details
│   └── SmartCharging.Cli/           # simulate and bench
├── tests/SmartCharging.Tests/       # 71 xUnit tests
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Algorithms with a reason:** modelled a real scheduling problem as a linear programme and solved it exactly as a min-cost flow, then compared it honestly with a heuristic and the industry default.
- **Layered .NET design:** pure domain, application services, thin minimal-API endpoints, options pattern with validation on start, dependency injection, source-generated logging.
- **Concurrency and background work:** coalescing `Channel` queue, `BackgroundService` with debounce, retries with back-off, a semaphore so plan versions never interleave, and a database constraint (not just code) against double-booked chargers.
- **Production safety:** idempotency keys, monotonic meter checks, immutable history via triggers, validated plans only, fail-safe fallback limits for stale plans.
- **Security:** hashed API keys with constant-time comparison and role-based policies.
- **Testing:** 71 tests: hand-worked optimiser cases, randomised property checks (water-filling fairness, no limit ever broken across seeded days), database guard tests and full HTTP tests through `WebApplicationFactory`.
- **Performance measurement:** benchmarks with real numbers, and a written trade-off between speed and optimality.

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release
```

## 📄 License

MIT. Calderbrook Depot, its vehicles and all data are synthetic. Prices and carbon follow the typical shape of a UK half-hourly tariff and grid mix but are not real market data.
