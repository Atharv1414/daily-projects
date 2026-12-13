# 📺 Kestrelview+ Ad Decision Server

An ad server for a fictional UK ad-funded streaming service. When a viewer reaches an ad break, the player asks this service what to show. In about 10 microseconds it checks every campaign against UK advertising rules (no junk-food ads between 05:30 and 21:00, no alcohol or gambling around children's programmes), the viewer's frequency caps and hourly ad load, each campaign's budget and delivery pace. It then builds the most valuable break with an exact knapsack optimiser. Budgets are reserved per impression and confirmed when the player's beacon says the ad actually played. A seeded week of 200,000 breaks shows that the obvious optimiser **loses 3.4% to greedy**. Adding shadow prices for scarce budgets turns that into **3.7% more revenue than greedy**, with zero policy or cap breaches.

## 🏛 Architecture

```mermaid
flowchart LR
    P[Player] -->|decision| D[DecisionService]
    D --> E[DecisionEngine:<br/>policy, caps, pacing,<br/>shadow prices, knapsack]
    E --> L[(BudgetLedger<br/>reserve/confirm/expire)]
    D -->|DecisionWrite| Q[(Bounded Channel)]
    P -->|beacons| B[BeaconService] -->|BeaconBatch| Q
    Q --> W[WriterWorker] --> DB[(SQLite)]
    W -->|confirm| L
    S[SweeperWorker] -->|release expired| L
```

The full design, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, `System.Threading.Channels`, `BackgroundService`, SQLite (migrations, append-only triggers), xUnit + `WebApplicationFactory`

## 🧩 The problem

An ad break is a small, time-critical optimisation problem:

- **Rules first.** UK rules restrict less healthy (HFSS) food and drink ads before 9pm, and alcohol and gambling ads must stay away from children's content. Breaking them is a regulatory issue, so a separate auditor re-checks every break.
- **Contracts second.** Sponsors and guaranteed campaigns have contracted impression goals that must be delivered evenly across the week, not burnt by Tuesday.
- **Money third.** A 90-second break with five slots and one-ad-per-category separation is a knapsack problem, and the greedy approach most ad servers start with leaves seconds unsold.
- **Reality.** Viewers abandon breaks, players retry requests, beacons arrive late or twice, and several requests race for a campaign's last impression.

## ✨ Features

- **Policy engine:** HFSS 05:30 to 21:00 in UK time (BST-aware), protected audiences (children's, U and PG), region, device, genre, break position and dayparts that wrap midnight. One rejection reason per line, visible in a trafficker-only trace.
- **Exact pod optimiser:** a multiple-choice knapsack (category = group), with 5-second units and a slot budget, plus branching for one-advertiser-per-break. It is checked against exhaustive search on 300 random breaks.
- **UK TV pricing:** CPMs per 30-second equivalent with length factors (10" = 50%, 60" = 200%). Sponsorships take slot one.
- **Pacing:** delivery is compared with a UK viewing curve rather than the clock. Lines ahead of plan are throttled by a stable hash; lines behind plan get up to 3× boost.
- **Shadow prices:** an online sell-through forecast per line charges each impression its opportunity cost when the budget will sell out anyway.
- **Two-phase budgets:** reserve, confirm, then expire. The cap is enforced under per-line locks and tested with 16 threads. Late beacons count and are flagged.
- **Idempotency everywhere:** a retried request id returns the same break (concurrent retries included), and a repeated beacon is a no-op through a primary key. The impression's line and price are copied from the decision, not trusted from the player.
- **Back-pressure:** one bounded channel feeds one SQLite writer, which keeps decisions ahead of their beacons. A full queue answers `503` with `Retry-After`.
- **Recovery:** on restart, delivered counts are rebuilt from impressions and 24 hours of household history from decisions.
- **API:** API-key auth (SHA-256, constant-time compare), three roles, line items with `ETag`/`If-Match` optimistic concurrency, RFC 9457 problem details, OpenAPI and a health check.
- **`adsim` CLI:** a seeded week simulation with an independent policy and frequency audit, and a throughput benchmark.

## 🚀 Quick start

```bash
dotnet build -c Release
dotnet run --project src/AdDecisioning.Cli -c Release -- simulate --requests 200000
dotnet run --project src/AdDecisioning.Api       # http://localhost:5090, seeds the demo campaign book
```

Development keys (hashed in `appsettings.json`): `dev-player-key`, `dev-trafficker-key`, `dev-viewer-key`.

```bash
curl -X POST localhost:5090/v1/decisions -H 'X-Api-Key: dev-player-key' -H 'Content-Type: application/json' \
  -d '{"requestId":"demo-001","householdId":"hh-004211","region":"Scotland","device":"ConnectedTv","contentId":"drama-118","genre":"drama","rating":"Fifteen","childrensContent":false,"position":"MidRoll","maxPodSeconds":90,"maxSlots":5}'
```

## 📟 Example output

`adsim simulate --requests 200000` (seed 7, a week of December 2026, 21 line items, 8% of breaks abandoned):

```text
Kestrelview+ week of 200,000 ad breaks, 21 line items, seed 7

                                          greedy      knapsack      knapsack
                                                     per break      + shadow
Revenue                                £8,066.89     £7,791.98     £8,367.79
Impressions                              509,224       520,213       511,632
Break fill (all seconds)                  82.5 %        80.0 %        85.9 %
Break fill (paid seconds)                 69.3 %        65.0 %        74.3 %
Sponsorship + guaranteed delivery        100.0 %       100.0 %       100.0 %
Impressions over a cap                         0             0             0
Policy audit problems                          0             0             0
Frequency-cap violations                       0             0             0
Abandoned breaks (released)               15,909        15,909        15,909
Decision p50 (µs)                            4.2           7.2           9.0
Decision p99 (µs)                           29.4          27.2          17.6

Revenue vs greedy: per-break knapsack -3.41%, knapsack + shadow prices +3.73%
```

**Why the per-break optimum loses:** standard campaigns buy a fixed number of impressions. When they are going to sell out anyway, impressions are the scarce resource, not break seconds. The per-break optimiser happily spends a capped impression on a 10" spot at half price. The shadow price makes it see that opportunity cost, and paid fill rises from 69.3% to 74.3%.

`adsim bench --requests 200000` (Apple silicon, Release, after warm-up):

```text
trace=False 200,000 decisions in 2,994 ms = 66,796 decisions/s single-threaded
trace=True  200,000 decisions in 3,188 ms = 62,738 decisions/s single-threaded
```

A real API call (abridged): a drama break in Scotland gets the sponsor ident first, then four guaranteed spots that fill all 90 seconds:

```text
slot 1  spon-drama-larkfield  10s  Sponsorship  2100 millipence
slot 2  gua-scot-lager        30s  Guaranteed   2900
slot 3  gua-autumn-cars       20s  Guaranteed   2240
slot 4  gua-travel-ferries    20s  Guaranteed   2000
slot 5  gua-xmas-retail       10s  Guaranteed   1200
```

A trafficker preview of a children's pre-roll gives the trace outcome counts `Placed 2, ProtectedAudience 6, Genre 3, LostInOptimiser 7, Region 2, Device 1`.

## 🏗 Project structure

```text
src/
  AdDecisioning.Domain/        pure logic, no I/O
    Model.cs                   line items, requests, length factors, pod value
    Policy.cs                  UK rules + targeting, independent PolicyAuditor
    Pacing.cs                  traffic curve, pacing controller, stable hash
    ShadowPricing.cs           sell-through forecast and opportunity cost
    Ledger.cs                  BudgetLedger (two-phase), FrequencyStore
    PodOptimiser.cs            knapsack and greedy assemblers
    DecisionEngine.cs          the request pipeline
    Scenario.cs, Simulation.cs seeded campaign book, request stream, week simulator
  AdDecisioning.Application/   services, SQLite store + migrations, Channel writer, sweeper
  AdDecisioning.Api/           minimal API endpoints, API-key auth, problem details
  AdDecisioning.Cli/           adsim simulate | bench
tests/AdDecisioning.Tests/     66 xUnit tests
```

## 🎯 Skills demonstrated

- **Algorithms with proof:** an exact DP optimiser verified against brute force, a measured baseline, and the honest finding that a naive optimum loses before the shadow-price fix.
- **Concurrency:** per-line locks guard cap checks, the book is swapped lock-free, concurrent retries are deduplicated, and a single-writer channel applies back-pressure.
- **Correctness under failure:** two-phase reservations with expiry, idempotent beacons, late-beacon handling and crash recovery from the database.
- **Domain care:** UK HFSS timing in local time with BST, protected audiences, frequency and ad-load caps, and a separate auditor so the filter cannot mark its own homework.
- **API craft:** role-based API keys, optimistic concurrency with `ETag`/`If-Match`, problem details, `503` + `Retry-After`, and OpenAPI.

## 🧪 Running tests

```bash
dotnet test -c Release
```

The 66 tests cover policy edge cases (watershed minutes, BST, wrapped dayparts), the optimiser against exhaustive search, ledger contention with 16 threads, pacing and shadow prices, concurrent decisions under audit, API auth, round trips and concurrency, and persistence (restart recovery, append-only triggers, sweeper release).

## 📄 License

MIT. Kestrelview+ and every advertiser in the demo book are fictional.
