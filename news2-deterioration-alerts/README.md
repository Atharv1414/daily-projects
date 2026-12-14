# 🩺 WardWatch: NEWS2 Deterioration Alerting Service

A back-end service for a hospital ward that scores bedside observations with the **National Early Warning Score 2 (NEWS2)**, works out when each patient's next set of observations is due, and runs the **escalation ladder** when a patient deteriorates: nurse in charge → ward doctor → critical care outreach → medical registrar, with deadlines to acknowledge and to review. Bedside monitors upload in batches through a bounded queue, nurses enter sets by hand, and the nurses' station watches a live event stream. A seeded ward simulation then compares six alerting policies on detection, lead time and alert burden.

## 🏛 Architecture

```mermaid
flowchart LR
    M[Bedside monitors] -- "POST /ingest (batch, API key)" --> Q[[IngestBuffer<br/>bounded Channel]]
    N[Nurse / doctor] -- "POST /patients/{id}/observations<br/>acknowledge / resolve" --> API
    Q --> W[IngestWorker]
    W --> S
    API[ASP.NET Core minimal API<br/>API-key auth, role ladder] --> S[WardService<br/>one async lock]
    T[SweeperWorker<br/>PeriodicTimer + TimeProvider] -- Tick --> S
    S --> E[WardEngine<br/>pure, deterministic]
    E --> NS[News2 scorer<br/>+ MonitoringPolicy]
    S -- "events, one transaction" --> DB[(SQLite<br/>append-only history,<br/>immutable chart)]
    S -- publish --> H[EventHub<br/>per-screen bounded channels]
    H -- "SSE /wards/{ward}/events" --> B[Ward board screen]
```

The design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, Server-Sent Events, `System.Threading.Channels`, `BackgroundService` + `TimeProvider`, SQLite (Microsoft.Data.Sqlite, embedded migrations, triggers), xUnit + `WebApplicationFactory`

## 🧩 The problem

NHS trusts use NEWS2 to spot patients who are getting worse on a ward. Scoring a set of observations is the easy part. The parts that go wrong in practice are these:

* **The schedule.** The score sets how often observations are needed (12-hourly at 0, hourly at 5, about every 15 minutes at 7+). Missed or late sets are a recurring theme in serious incident reports.
* **The escalation.** An alert has to reach the right person, and climb the ladder if nobody responds. An acknowledgement must not stop the clock if nobody then comes to see the patient.
* **Messy input.** Monitors re-send batches, upload late, send partial sets, or send a set with the same id but different numbers.
* **SpO2 scale 2.** Patients with COPD who run at 88–92% score as permanently unwell on scale 1. Only a doctor should be able to switch a patient to scale 2.

WardWatch handles each of these and records every alert change in an append-only audit trail.

## ✨ Features

* **NEWS2 scoring** of all seven parameters, both SpO2 scales, ACVPU with new confusion, and the single-red-parameter rule. Every band boundary has a test. **Partial sets** score as a lower bound, list the missing parameters, and never count as an on-time set.
* **Monitoring schedule** per patient (RCP chart 2; the zero-score interval is configurable because many acute wards use 4-hourly), with a grace period. An **overdue-observations alert** goes to the nurse, and a fresh complete set clears it.
* **Alert state machine:** raised → acknowledged → resolved. An alert that is not acknowledged in time climbs the ladder and re-notifies at the top. If it is acknowledged but nobody reviews the patient in time, it re-opens one tier up. A worse score upgrades the open alert and restarts its clock. A better score never closes an alert on its own: a person must resolve it with a note.
* **Rising-trend alert:** a score up 3 or more on the patient's own 12-hour baseline raises an alert to the nurse in charge before the score reaches "medium".
* **Role ladder:** a responder can only acknowledge alerts at or below their tier. Only a doctor can prescribe scale 2, and the change re-scores the current set straight away.
* **Idempotent device ingest:** the message id is the idempotency key. A same-content re-send is a no-op, a different-content re-send is a 409, a late upload is charted but never alerts, and future or more-than-24-hour-old timestamps are rejected.
* **Back-pressure:** monitors upload into a bounded `Channel`. When it is full they get `503 Retry-After` and keep their own buffer.
* **Live ward board** over Server-Sent Events. Each screen has its own bounded, drop-oldest buffer, so a frozen screen cannot slow scoring down.
* **Audit:** observations are immutable and `alert_history` is append-only (both enforced by SQLite triggers). A **response-time report** gives the median and 90th-percentile minutes to acknowledge, by risk band.
* **Restart-safe:** the engine is rebuilt from SQLite on start-up, keeping alert ids, escalation counts, schedules and the recent message ids used to spot duplicates.
* **Ward simulator** (`wardsim`): 762 synthetic admissions replayed under six policies, where the policy itself decides how often the nurse takes observations.

## 🚀 Quick start

```bash
dotnet run --project src/WardWatch.Api          # http://localhost:5090, seeds a demo ward "AMU-7"
curl -H "X-Api-Key: demo-viewer-key" http://localhost:5090/wards/AMU-7/board
dotnet run --project src/WardWatch.Sim -c Release -- compare --days 120
dotnet run --project src/WardWatch.Sim -c Release -- bench
```

The demo API keys are `demo-monitor-key`, `demo-nurse-key`, `demo-nic-key`, `demo-doctor-key`, `demo-outreach-key`, `demo-registrar-key` and `demo-viewer-key`. Only their SHA-256 hashes are stored in `appsettings.json`. OpenAPI is at `/openapi/v1.json`.

## 📟 Example output

The board for the seeded ward (`GET /wards/AMU-7/board`), sickest first. Patient JT is on scale 2 and scores 2 instead of 7:

```text
 B5 DW Scale1 score=15 risk=High      next=09:25 #3 Score High -> Outreach
 B3 OK Scale1 score=8  risk=High      next=09:25 #1 Score High -> Outreach
 B4 SP Scale1 score=3  risk=LowMedium next=10:10 #2 SingleParameter LowMedium -> NurseInCharge
 B2 JT Scale2 score=2  risk=Low       next=13:10
 B1 MA Scale1 score=0  risk=Low       next=21:10
 B6 HL Scale1 score=0  risk=Low       next=21:10
```

A nurse tries to acknowledge the high-risk alert, then outreach acknowledges and resolves it (`/alerts/3/history`):

```text
403: Alert 3 is with Outreach: a RegisteredNurse cannot acknowledge it.
Resolved outreach-team CCOT review: sepsis six given, referred to HDU
[{"seq":3,"change":"Raised","tier":"Outreach","status":"Open","detail":"score 15"},
 {"seq":4,"change":"Acknowledged","tier":"Outreach","status":"Acknowledged","detail":"by outreach-team (Outreach)"},
 {"seq":5,"change":"Resolved","tier":"Outreach","status":"Resolved","detail":"by outreach-team: CCOT review: sepsis six given, referred to HDU"}]
```

### 📊 Which alerting policy works? (`wardsim compare --days 120`)

The ward has 28 beds and runs for 120 days (seed 2026), giving 762 admissions. 80 of them have COPD and 93 deteriorate to an unplanned critical-care transfer (91 of those fall inside the window). A deterioration counts as "caught" if a clinical alert fired between 24 hours and 30 minutes before it.

| Policy | Caught >=30 min early | Median lead (h) | Clinical alerts / 100 bed-days | Alerts not followed by an event in 24 h | Obs sets / bed-day | Escalations |
|---|---:|---:|---:|---:|---:|---:|
| WardWatch: NEWS2 + rising trend | 53/91 (58 %) | 4.7 | 14.6 | 36 % | 3.2 | 324 |
| WardWatch with a 4-hourly minimum | 72/91 (79 %) | 6.4 | 24.5 | 51 % | 5.8 | 412 |
| RCP NEWS2 (aggregate + single red) | 50/91 (55 %) | 4.7 | 13.8 | 35 % | 3.2 | 324 |
| Aggregate >= 5 only | 44/91 (48 %) | 4.7 | 11.3 | 31 % | 3.2 | 324 |
| Fixed 4-hourly round, aggregate >= 5 | 59/91 (65 %) | 3.6 | 6.3 | 50 % | 5.7 | 96 |
| WardWatch, but scale 1 for everyone | 63/91 (69 %) | 4.2 | 172.0 | 93 % | 4.6 | 3926 |

What it shows (synthetic physiology, so these are directions, not clinical evidence):

* **How often observations are taken matters more than the alert rule.** A stable patient who scores 0 is seen every 12 hours, so a deterioration that develops over 4–24 hours is often missed between sets. A 4-hourly minimum catches 79% instead of 58%, with 1.8× the observation workload.
* **The single-red and trend rules each add a few detections** (48% → 55% → 58%) for a small rise in alert burden.
* **SpO2 scale 2 is essential.** Scoring the COPD patients on scale 1 raises the alert rate 12-fold (172 per 100 bed-days, 93% of them not followed by an event) and produces 3,926 escalations. That is alarm fatigue in a single number.
* A fixed 4-hourly round with no single-red rule raises fewer alerts, but gives shorter warning (3.6 h) than NEWS2 with a 4-hourly minimum (6.4 h).

### ⚡ Performance (`wardsim bench`, Release, Apple silicon)

```text
News2.Score: 7.56 M sets/s (checksum 22220532)
WardEngine.Record (2,000 patients, alerts + ticks): 349,751 sets/s, 2.86 µs each
```

A large hospital produces a few sets per second, so scoring and alert logic are never the bottleneck. The single SQLite transaction per batch is what limits throughput, which is why devices upload in batches.

## 🏗 Project structure

```text
news2-deterioration-alerts/
├── src/WardWatch.Domain/          # pure: News2 scorer, MonitoringPolicy, EscalationPolicy, WardEngine, WardSimulation
├── src/WardWatch.Application/     # WardService (lock + transaction + publish), IngestBuffer/IngestWorker,
│   ├── Persistence/               #   SweeperWorker, EventHub; WardStore, Database, Migrations/V001__ward_schema.sql
│   └── Services/
├── src/WardWatch.Api/             # minimal API endpoints, API-key auth + role ladder, problem details, SSE
├── src/WardWatch.Sim/             # wardsim: policy comparison and benchmark
├── tests/WardWatch.Tests/         # 52 test methods / 105 cases: scoring bands, engine, persistence, API
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

* **Turning a clinical standard into code:** the NEWS2 chart, both SpO2 scales and the monitoring frequencies as pure functions, with every boundary tested and a property test over 20,000 random sets.
* **Modelling a safety-critical state machine:** escalation ladders, acknowledgement and review deadlines, upgrades, and the "improvement never silently closes an alert" rule.
* **Reliable ingestion:** idempotency keys with conflict detection, late and out-of-order data, partial records, a bounded queue with `503` back-pressure.
* **Concurrency and consistency:** one async lock around engine + transaction + publish. A failed write rebuilds memory from the database, so memory never claims an alert that was not saved.
* **Real-time delivery:** .NET 10 `TypedResults.ServerSentEvents`, with per-subscriber drop-oldest channels.
* **Testability:** the domain takes time as a parameter and the services use an injected `TimeProvider`, so tests can drive clocks precisely. Integration tests use `WebApplicationFactory` with a temp-file SQLite database.
* **Evidence over assertion:** a simulator that measures the trade-off between catching deterioration and alarm fatigue, and reports a result that is not flattering (the RCP 12-hourly interval misses deteriorations).

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release      # 105 passing
```

> WardWatch is a portfolio project with synthetic data. It is not a medical device and must not be used for patient care.

## 📄 License

MIT. See [LICENSE](LICENSE).
