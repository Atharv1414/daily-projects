# 🏠 Home Insurance Policy Event Store

An event-sourced policy administration API for a UK home insurer. Every quote, bind, mid-term change, claim, cancellation and renewal is stored as an immutable event in an append-only log, and everything else (the policy's current state, the policy list, the finance ledger, the claims register) is rebuilt from that log. That makes it possible to answer the questions an insurer's auditors and complaint handlers actually ask: *what cover did this customer have on the day of the flood?* and *what did we know when we made that decision?*

## 🏛 Architecture

```mermaid
flowchart LR
    Client[Underwriters · claims handlers · auditors] -->|X-Api-Key, If-Match, Idempotency-Key| Api[ASP.NET Core minimal API]
    Api --> Svc[PolicyService<br/>load → decide → append<br/>retry on version conflict]
    Svc --> Dec[PolicyDecider + PremiumCalculator<br/>pure domain rules]
    Svc --> Log[(SQLite event log<br/>append-only, versioned streams,<br/>idempotency keys, snapshots)]
    Log --> Proj[ProjectionWorker<br/>catch-up subscriptions]
    Proj --> RM[(Read models<br/>policy summary · premium ledger · claims register)]
    Api -->|reports, lists, minPosition| RM
```

The design write-up, with the trade-offs I weighed, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, Microsoft.Data.Sqlite (hand-written SQL, window functions, append-only triggers), checksummed SQL migrations, `BackgroundService` + `System.Threading.Channels`, OpenAPI, API-key auth with role policies, xUnit + `WebApplicationFactory`, Docker

## 🧩 The problem

A policy administration system that only stores "the current policy" loses the story. When a customer claims for a burst pipe in July, the handler needs the cover that applied in July, not today's, and when the FCA asks why a refund was refused, the firm needs to show what it knew at the time. Insurers bolt on audit tables to answer this, and they drift from the truth.

Event sourcing answers it by construction: the events *are* the truth, and every view is derived. The engineering work is in doing that safely: two handlers updating the same policy at once, a client retrying a request after a timeout, events written in 2025 that no longer match today's code, and read models that must reconcile with the log to the penny.

## ✨ Features

- **Event store on SQLite.** Streams with optimistic concurrency (`BEGIN IMMEDIATE`, head-version check, `UNIQUE(stream_id, stream_version)`), a gap-free global position for subscribers, and database triggers that make `UPDATE`/`DELETE` on events impossible.
- **Retries that re-decide.** When two writers race, the loser reloads and runs the business rules again against the new state (so the second claim gets claim number C02, not a duplicate C01). Clients can opt out with `If-Match` and get a `409` with the current version.
- **Idempotent commands.** An `Idempotency-Key` header is stored with the append in the same transaction; a retried bind returns the original result instead of "already live". Quotes derive their policy id from the key, so a retried quote finds the same policy.
- **Schema evolution with upcasters.** v1 quotes stored a single premium in pounds; v2 stores net, IPT, gross in pence and the rating steps. Old events are upcast on read (IPT backed out of the gross) and never rewritten. A missing upcaster fails at startup, and a newer-than-known event version is refused.
- **Bitemporal queries.** `GET /policies/{id}?asAt=…` replays only events recorded by then ("what did we know?"); `GET /policies/{id}/cover?on=…` returns the cover segment in force on a date ("what applied?").
- **Snapshots** every N events, ignored when their schema version is stale; a test proves snapshot + tail equals full replay.
- **Three projections with exactly-once checkpoints.** Policy summary, premium ledger (gross written premium by accounting month, with a running total) and claims register. Each moves its own checkpoint in the same transaction as its rows, and can be rebuilt from position 0 through an admin endpoint.
- **Read-your-writes on demand.** Commands return their `X-Event-Position`; list queries accept `minPosition` and wait for the projections, or flag `X-Read-Model-Stale`.
- **Real UK home-insurance rules.** Rating with area bands, property age, flood risk, accidental damage, voluntary excess and no-claims discount, a minimum premium and 12% Insurance Premium Tax, with every step stored for explainability. Flood Re's post-2009 new-build exclusion, pro-rata mid-term adjustments with a £5 small-charge waiver, 14-day cooling-off, claim excesses by peril, and renewal with 4% index-linking and an NCD step-back after a paid claim.
- **A portfolio simulator** that sends two years of a 5,000-policy book through the real command path at simulated times, including commands the rules refuse.

## 🚀 Quick start

```bash
cd home-insurance-event-store
dotnet run --project src/PolicyStore.Api      # Development: seeds 1,500 simulated policies, listens on :5110
```

Development API keys (only valid in `appsettings.Development.json`): `dev-underwriter`, `dev-claims`, `dev-auditor`, `dev-admin`.

```bash
curl -X POST localhost:5110/policies/quotes -H "X-Api-Key: dev-underwriter" -H "Content-Type: application/json" -H "Idempotency-Key: demo-1" -d '{"holderName":"Eilidh Fraser","dateOfBirth":"1987-04-12","email":"eilidh@example.co.uk","postcode":"eh9 1ab","propertyType":"Terraced","yearBuilt":1898,"bedrooms":3,"floodRisk":"Low","buildingsSumInsured":420000,"contentsSumInsured":55000,"voluntaryExcess":250,"accidentalDamage":true,"noClaimsYears":5}'
```

The OpenAPI document is at `/openapi/v1.json`. `make bench` runs the benchmark below.

## 📟 Example output

Real responses from the running API (`dotnet run`, Development profile, 1,500 seeded policies), condensed from the JSON. A quote shows every rating step:

```text
b83cee97-4090-508d-224f-eff4c26e87c3 1 Quoted QFB42C32DAC
net £308.93 · IPT £37.07 · gross £346.00
  Buildings base rate            0.62  →  £260.40
  Area band B (EH)               0.98  →  £255.19
  Property type Terraced         0.95  →  £242.43
  Built 1898                     1.18  →  £286.07
  Flood risk Low                 1.00  →  £286.07
  Contents base rate             2.95  →  £162.25
  Area band B (EH)               0.98  →  £159.01
  Bedrooms 3                     1.04  →  £165.37
  Sections combined              1     →  £451.44
  Accidental damage              1.12  →  £505.61
  Voluntary excess £250.00       0.94  →  £475.27
  No-claims discount (5 years)   0.65  →  £308.93
```

Binding with `If-Match: "1"`, then reusing that stale version, then breaking a rule:

```text
POST /bind            → 200  version 2, position 3867, HH37C9D90B Live 2026-11-30 → 2027-11-29   (ETag: "2", X-Event-Position: 3867)
POST /cancellation    → 409  {"detail":"Stream policy-b83c… is at version 2, not 1.","code":"version-conflict","currentVersion":2}
POST /renewal (auditor)  → 403
POST /renewal         → 422  {"detail":"Renewal opens 30 days before expiry (2027-11-29).","code":"outside-renewal-window"}
GET /admin/projections → [{"name":"policy-summary","position":3868,"head":3868,"lag":0}, {"name":"premium-ledger",…,"lag":0}, {"name":"claims-register",…,"lag":0}]
```

Benchmark (`make bench`, Release build, Apple silicon laptop, 5,000 policies, seed 42):

```text
Simulated 5,000 policies: 12,919 commands (12,723 accepted, 196 refused by rules), 12,723 events
  write path: 4,566 commands/s (load + decide + append, one transaction each)
  refusals: not-live 78, not-bindable 47, unknown-claim 31, not-covered 19, declined 9, no-cover-on-date 9, not-on-cover 3
Projections: 38,169 event applications in 736 ms (51,852/s across 3 read models)
500-event stream load: full replay 3.46 ms, from snapshot 0.03 ms (125.2x faster)

Month    New business    Renewals  Adjustments  Cancellations   Net GWP     Cumulative
2025-06       £68,669          £0         £309          -£737     £68,240      £363,385
2025-12       £76,178          £0        -£652        -£2,338     £73,188      £761,514
2026-01       £53,418     £14,193        -£248        -£2,434     £64,930      £826,444
2026-06            £0     £55,708        -£170          -£606     £54,932    £1,099,041
…
Peril              Claims  Open  Settled  Withdrawn        Paid   Avg paid
Flood                  34     0       28          6    £151,978     £5,428
Theft                  42     0       34          8     £57,455     £1,690
Fire                   19     0       16          3     £54,793     £3,425
Storm                  23     0       17          6     £37,588     £2,211
EscapeOfWater          26     0       20          6     £24,286     £1,214
AccidentalDamage        8     0        7          1     £23,617     £3,374

Worst 5 postcode areas by loss ratio (min 30 policies):
  #1 M   written   £116,391  paid    £74,791  loss ratio 64.3 %
  #2 RG  written    £41,353  paid    £25,281  loss ratio 61.1 %
  #3 CF  written    £51,672  paid    £31,441  loss ratio 60.9 %
```

The snapshot figure is for a stream whose snapshot is at its head, so loading is one row; in normal use a load reads the snapshot plus up to `SnapshotEvery - 1` events. The write path is bounded by one fsync-light SQLite transaction per command (WAL, `synchronous=NORMAL`).

## 🏗 Project structure

```text
home-insurance-event-store/
├── PolicyStore.slnx · Directory.Build.props · global.json · Makefile · Dockerfile
├── src/
│   ├── PolicyStore.Domain/        Money (pence), risk and cover, rating tables, events, PolicyState.Evolve, PolicyDecider
│   ├── PolicyStore.EventStore/    SqliteEventStore, SchemaMigrator, Migrations/V001–V004 *.sql
│   ├── PolicyStore.Application/   PolicyService, EventSerializer + upcasters, projections + engine + worker, queries, simulator
│   ├── PolicyStore.Api/           minimal API endpoints, contracts, API-key auth, problem-details error handler
│   └── PolicyStore.Bench/         write/replay/projection benchmark and book reports
├── tests/PolicyStore.Tests/       68 xUnit tests: domain rules, store, serialisation, projections, HTTP API
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Event sourcing and CQRS done properly:** versioned streams, optimistic concurrency with re-decide-on-retry, a gap-free global log, catch-up projections with transactional checkpoints, snapshots and rebuilds.
- **Distributed-systems hygiene:** idempotency keys stored atomically with the write, `If-Match`/ETag concurrency for clients, read-your-writes via log positions, and append-only enforced in the database itself.
- **Schema evolution:** upcaster chains validated at startup, plus checksummed SQL migrations that catch an edited script that has already run.
- **Domain modelling:** a pure decision function for every rule (rating, underwriting, pro-rata, excesses, cooling-off, NCD step-back), so each rule is unit-testable without a database.
- **Data correctness:** money in pence, and a test that reconciles the finance ledger to the event streams to the penny across a simulated book.
- **Modern .NET:** minimal APIs, `IExceptionHandler` + RFC 9457 problem details, options validation, source-generated logging, `BackgroundService` with a bounded `Channel` for nudges, analyzers and warnings as errors.

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release
```

68 tests: rating and pro-rata maths, every refusal path in the decider, concurrency conflicts and 12 parallel writers on one policy, idempotent replays, append-only triggers, migration drift, upcasting v1 events stored in the log, snapshot equivalence, as-at replays, projection rebuilds that reproduce the same reports, ledger reconciliation, and the HTTP API (auth, roles, ETags, idempotency, problem details, read-your-writes).

## 📄 License

MIT. See [LICENSE](LICENSE). The insurer, rates and customers are fictional.
