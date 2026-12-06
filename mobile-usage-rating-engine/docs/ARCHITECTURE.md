# Architecture: Mobile Usage Rating Engine

The engine turns raw call detail records (CDRs) from a mobile network's mediation platform into charged usage and monthly bills for **Kittiwake Mobile**, a fictional UK MVNO. It has four layers and two front doors.

```mermaid
flowchart LR
    subgraph Interfaces
        API["MobileRating.Api<br/>ASP.NET Core minimal API<br/>X-Api-Key auth + role policies"]
        CLI["MobileRating.Cli<br/>demo · bench · generate"]
    end
    subgraph Application
        PIPE["IngestionPipeline<br/>reader → partitioner → N workers<br/>bounded Channels"]
        RS["RatingService<br/>validate · dedupe · order check<br/>re-rate · late records"]
        BS["BillingService<br/>close cycle · issue bills"]
        AS["AccountService<br/>subscribers · balances · history"]
    end
    subgraph Domain["Domain (pure, no I/O)"]
        V[UsageValidator]
        NP[NumberPlan]
        R[Rater]
        BC[BillCalculator]
    end
    subgraph Persistence
        DB[("SQLite (WAL)<br/>usage_events · rated_events<br/>cycle_state · bills · rerate_log")]
    end
    API --> PIPE & RS & BS & AS
    CLI --> PIPE & RS & BS
    PIPE --> RS
    RS --> V & R
    R --> NP
    BS --> BC
    RS & BS & AS --> DB
```

| Project | Responsibility |
|---|---|
| `MobileRating.Domain` | Records (`UsageEvent`, `Plan`, `Subscriber`, `RatedEvent`, `Bill`), the UK numbering plan, roaming zones, billing cycles in UK local time, the `Rater` and `BillCalculator`. No I/O at all. |
| `MobileRating.Application` | Use cases (`RatingService`, `BillingService`, `AccountService`), the Channels pipeline, the CSV reader, SQL migrations, the SQLite store, the seeded data generator, options. |
| `MobileRating.Api` | Minimal API endpoints, API-key authentication with role policies, problem-details error mapping. |
| `MobileRating.Cli` | Demo scenario, benchmark and CSV generator. |
| `MobileRating.Tests` | xUnit: domain rules, services against a real SQLite file, the API through `WebApplicationFactory`. |

## Rating a record

1. **Validate** (`UsageValidator`): UK MSISDN, ISO country, no future timestamps, plausible quantities (a voice record over 4 hours or a data record over 50 GiB is corrupt), destination present for voice and SMS. Every problem is returned, not just the first.
2. **Deduplicate**: `(source, event_id)` is the primary key of `usage_events`. Redelivered records are counted as duplicates and never rated twice.
3. **Order check**: each subscriber-cycle keeps a `CycleState` (allowance used, charges against the spend cap, EU pass days, and the last record rated). A record that sorts before the last one rated triggers a **replay of that cycle** in event-time order.
4. **Rate** (`Rater.Rate`): classify the destination, pick the roaming zone, split the quantity between allowance and out-of-bundle, apply per-second charging with a one-minute minimum (only when no allowance was used), EU daily pass or roam-like-home fair use, and finally the customer's spend cap.
5. **Persist**: the rated record, the updated state and any re-rate audit row, in the same transaction.

## Key decisions and trade-offs

| Decision | Chosen | Rejected, and why |
|---|---|---|
| Where state lives | One `CycleState` JSON per subscriber-cycle, read and written inside the rating transaction | Recomputing allowance from `SUM()` over rated events on every record: simple but O(n) per record, and it cannot express EU pass days or the cap flag cleanly. |
| Out-of-order records | Deterministic replay of the affected open cycle, audited in `rerate_log` | Rating in arrival order: cheaper, but then who pays for the 251st minute depends on network delivery order, so two identical months can produce different bills. Delta corrections: complex and error-prone with caps and passes. |
| Late records for billed cycles | Rated against the closed cycle's final state, billed on the next open cycle as "late usage" | Reopening an issued bill: bills are legal documents, so a trigger makes them immutable. |
| Concurrency | One `BEGIN IMMEDIATE` transaction per batch, plus hashing each subscriber to one worker | Optimistic version columns on `cycle_state`: more parallelism, but every conflict means re-rating, and SQLite has a single writer anyway. The concurrency test runs two writers at one subscriber and checks the allowance is never spent twice. |
| Pipeline | `System.Threading.Channels`, bounded, `FullMode = Wait`, stable FNV-1a partitioning | Unbounded queues (memory grows with file size); random partitioning (breaks per-subscriber order and forces far more re-rates). |
| Money | `decimal` everywhere, stored as invariant TEXT; rounding to pence once per bill line | `double`, or rounding every record (a 1p error per record adds up to pounds per bill). |
| Rater design | A pure static function of (record, plan, subscriber, state) | Rating logic inside the service: harder to test, and the in-memory benchmark shows 1.4M records/s with no I/O. |
| Auth | API keys stored as SHA-256 hashes, constant-time compare, three roles (mediation ingests, billing runs bills, care reads) | JWT: there is no end user here, only systems and teams. |

## Regulatory and pricing rules modelled

- Ofcom **unbundled tariffs** for 084/087/09 numbers: our access charge plus the number holder's service charge.
- **Premium-rate barring** unless the customer opted in.
- **Free-to-caller** numbers (080, 116, 111) and **emergency** calls (999/112), which are free even abroad and even when the spend cap is reached.
- **Spend caps**: the record that crosses the cap is truncated to the remaining headroom, then chargeable usage is barred while inclusive usage continues.
- **EU roaming**: a daily pass charged once per UK calendar day on plans without roaming, or roam-like-home with a fair-use limit and per-MB surcharge.
- **Billing cycles in UK local time** (a record at 23:30 UTC on 31 October during BST is in November).
- Monthly fee **pro-rated by day** for mid-month joiners. VAT shown as one-sixth of the VAT-inclusive total.

## Performance (Apple M2, Release, 203,922 records, 5,000 subscribers)

| Stage | Throughput |
|---|---|
| `Rater` in memory | 1,429,837 records/s |
| Pipeline to SQLite, 1 worker | 4,136 rows/s (156 cycle replays, 64,240 records re-rated) |
| Pipeline to SQLite, 4 workers | 5,749 rows/s (45 cycle replays, 22,541 records re-rated) |

The database, not the rater, is the bottleneck: SQLite has one writer, so extra workers help mainly by grouping records per subscriber into bigger batches (fewer replays). The generator shuffles about 4% of records out of order on purpose, which is why replays appear at all.

## Known limitations and next steps

- One SQLite file and a single writer. A production system would shard subscribers across databases (the partitioning already makes that a small change) or move to PostgreSQL with row locks per subscriber-cycle.
- Replay cost grows with the size of a cycle. A checkpointed state per day would bound it.
- Plans are a static catalogue in code; plan changes mid-cycle are not modelled.
- No real-time (online) charging or balance notifications such as the 80%/100% allowance texts Ofcom expects.
- No Dockerfile: the API runs with `dotnet run` and SQLite.
