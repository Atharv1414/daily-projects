# WardWatch architecture

```mermaid
flowchart TB
    subgraph Api["WardWatch.Api"]
        EP[Minimal API endpoints]
        AUTH[ApiKeyHandler: SHA-256, constant time<br/>roles = rungs of the ladder]
        ERR[ErrorHandler: DomainException to 403/404/409/422, Overloaded to 503]
        SSE[SSE stream]
    end
    subgraph App["WardWatch.Application"]
        WS[WardService<br/>SemaphoreSlim: engine, then transaction, then publish]
        IB[IngestBuffer: bounded Channel, Wait mode, TryWrite]
        IW[IngestWorker]
        SW[SweeperWorker: PeriodicTimer on TimeProvider]
        HUB[EventHub: bounded DropOldest channel per screen]
        ST[WardStore]
    end
    subgraph Domain["WardWatch.Domain (no I/O)"]
        ENG[WardEngine]
        N2[News2 + VitalsValidator]
        POL[MonitoringPolicy + EscalationPolicy]
        SIM[WardSimulation]
    end
    EP --> WS
    EP --> IB --> IW --> WS
    SW --> WS
    WS --> ENG --> N2
    ENG --> POL
    WS --> ST --> DB[(SQLite)]
    WS --> HUB --> SSE
```

## Data model

| Table | Purpose | Guarantees |
|---|---|---|
| `patients` | ward, bed, initials, SpO2 scale, next due time | partial unique index: one current patient per bed |
| `observations` | the chart; `message_id` is the idempotency key | `BEFORE UPDATE/DELETE` triggers: immutable |
| `alerts` | current state of each alert | `CHECK (status = 'Resolved') = (closed_at IS NOT NULL)` |
| `alert_history` | every alert change, with tier and detail | append-only (triggers) |
| `scale_changes` | who prescribed scale 2 and when | audit |

## Key decisions and trade-offs

**A pure, deterministic engine.** `WardEngine` takes `now` as a parameter, does no I/O and returns events. *Chosen* because escalation is all about clocks, and tests need to say "30 minutes later" exactly. The simulator also reuses the same engine for 120 simulated days in about a second. *Rejected:* timers per alert (`Task.Delay` per patient), which are hard to test, lost on restart, and leak if an alert changes.

**One async lock around engine + transaction + publish.** *Chosen* because a ward produces a few events per second, and correctness matters more than parallelism. For example, an acknowledgement racing an escalation must have one winner. *Rejected:* lock striping per patient (more throughput, but discharge, bed moves and ward-wide ticks cross patients), and a single-writer channel for every command (callers need synchronous answers such as 403/409). If a database write fails, the engine is **rebuilt from SQLite** before the error is returned, so memory never holds an alert that was not saved.

**Improving scores never close alerts.** A later normal set updates the alert's score but leaves it open until someone resolves it with a note. *Trade-off:* more open alerts on the board. *Why:* "the next set looked fine" is exactly how a deterioration gets missed between a spike and a crash. Serious incident reviews ask who saw the patient, not what the next number was.

**An acknowledgement starts a review clock.** Acknowledging an alert does not stop the clock. If the alert is not resolved within the review window, it re-opens one tier up. This deals with "acknowledged on the pager, never came".

**Partial sets are a lower bound.** If the partial score already triggers, the alert is raised. Otherwise the set is charted but does not satisfy the schedule. *Rejected:* imputing missing values from the last set (it hides a monitor that has stopped measuring) and rejecting partial sets (it loses real information).

**Late uploads are charted and feed the trend, but never alert.** Newer evidence supersedes them. An old high score arriving after a newer normal score should be visible on the chart, not page the outreach team.

**Idempotency in two layers.** The engine remembers message ids for the 24-hour backdating window (fast, and it detects conflicts by content hash). Older re-sends are caught by the `observations` primary key and reported as duplicates. *Trade-off:* a conflicting re-send older than 24 hours is reported as a duplicate rather than a conflict.

**Back-pressure at the door.** The ingest channel is bounded, and the endpoint uses `TryWrite`, returning `503 Retry-After` when it is full. Monitors already buffer, so letting them hold the backlog is safer than this service holding an unbounded queue that is lost on restart.

**Event stream drops, the board is truth.** Each SSE subscriber has a bounded `DropOldest` channel. A slow screen loses old events and re-reads `/board`. It never blocks scoring.

**Local policy is configuration.** RCP defines the response each risk band needs. Who responds, and how fast, is a trust decision, so the ladder and deadlines are an `EscalationPolicy` and the zero-score interval is an option. The simulator shows why this matters: a 4-hourly minimum catches 79% of deteriorations against 58% for the 12-hourly RCP minimum.

## Simulator design

Each admission has baseline physiology. COPD patients have a baseline of 88–92% and some are on oxygen. Patients also have brief harmless spikes (pain, a mild fever, a fast breathing rate), and 13% have a 4–24-hour deterioration with one of four patterns (sepsis, respiratory, bleed, neurological) ending in a critical-care transfer. Observations are taken when the engine says they are due, plus realistic lateness (10% of sets are 30–90 minutes late). Every policy sees identical patients and noise, so the differences come only from the policy.

## Known limitations and next steps

* There is no HL7v2/FHIR interface. A real deployment would take `Observation` resources from the monitor integration engine and push `Flag`/`Task` resources to the EPR.
* Paging and bleep integration is represented by events only.
* SQLite and one process per site. Scaling out would partition by ward (each ward's engine owned by one node) with Postgres and leader election.
* The simulator's physiology is invented. Its results show directions, not clinical evidence, and calibrating it on real deterioration data would be the next step.
* No UI beyond the SSE stream: a ward-board front end would subscribe to `/wards/{ward}/events`.
