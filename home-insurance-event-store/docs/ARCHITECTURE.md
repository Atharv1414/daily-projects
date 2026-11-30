# Architecture: Home Insurance Policy Event Store

## Overview

```mermaid
flowchart LR
    subgraph API["PolicyStore.Api (ASP.NET Core minimal APIs)"]
        EP[Endpoints<br/>API-key auth + role policies<br/>If-Match / Idempotency-Key]
        EH[ErrorHandler<br/>RFC 9457 problem details]
    end
    subgraph APP["PolicyStore.Application"]
        PS[PolicyService<br/>load → decide → append<br/>retry on conflict]
        SER[EventSerializer<br/>type registry + upcasters]
        PE[ProjectionEngine<br/>catch-up subscriptions]
        PW[ProjectionWorker<br/>BackgroundService + Channel nudges]
        Q[PolicyQueries]
        SIM[PortfolioSimulator]
    end
    subgraph DOM["PolicyStore.Domain (pure)"]
        DEC[PolicyDecider]
        ST[PolicyState.Evolve]
        RT[PremiumCalculator + RateTable]
    end
    subgraph ES["PolicyStore.EventStore (SQLite)"]
        EV[(events<br/>append-only triggers)]
        STR[(streams<br/>head versions)]
        PC[(processed_commands)]
        SN[(snapshots)]
        RM[(read models + checkpoints)]
        MIG[SchemaMigrator<br/>checksummed SQL]
    end
    EP --> PS --> DEC --> RT
    PS --> ST
    PS --> SER --> EV
    PS --> STR & PC & SN
    PW --> PE --> EV
    PE --> RM
    EP --> Q --> RM
    SIM --> PS
```

The write side and read side are separate (CQRS). Commands never read the read models; they rebuild the one
policy they need from its own event stream. Read models are disposable caches of the log that can be dropped
and rebuilt at any time.

## The write path

1. **Idempotency first.** If the request carries an `Idempotency-Key` that has already been processed, the
   service returns the original result (re-read from the stream) without deciding again. This matters because a
   retried "bind" would otherwise be refused by the rules ("already live") rather than answered.
2. **Load.** Read the latest snapshot for the stream (if its schema version matches), then fold any newer events.
3. **Decide.** `PolicyDecider.Decide(state, command, context)` is a pure function: the clock, rate table and policy
   id come in through `DecisionContext`. It returns new events or throws `PolicyRuleException` with a stable code.
4. **Append.** One SQLite transaction started with `BEGIN IMMEDIATE`: check `streams.version` equals the version we
   loaded, insert the events, move the head, record the idempotency key. `UNIQUE (stream_id, stream_version)` is a
   second line of defence.
5. **On conflict,** re-load and re-decide (up to `MaxConcurrencyRetries`). Re-deciding, not re-applying, is the
   point: the second attempt sees the other writer's events, so a claim number or a cancellation refund is
   computed against the true state. If the client pinned a version with `If-Match`, the conflict goes back to them
   as `409` with the current version instead.
6. **Snapshot** when the stream crosses a multiple of `SnapshotEvery` events.

## Key design decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Storage | SQLite with hand-written SQL (Microsoft.Data.Sqlite) | EF Core; EventStoreDB/Marten | An event store is two or three tables and a handful of exact queries. Raw SQL shows the concurrency mechanics clearly and has no ORM change tracking to fight. Marten (Postgres) is what I would use in production. |
| Concurrency | Optimistic, per stream, head version in a `streams` table | Pessimistic locks; global lock | Policies rarely see two writers at once; when they do, re-deciding is cheap and correct. |
| Event ordering for projections | `global_position` AUTOINCREMENT | Timestamps | SQLite serialises writers, so positions are gap-free and commit-ordered. On PostgreSQL this is **not** true (a sequence value can commit after a later one), so I'd need a transaction-id watermark or an outbox table there. |
| Exactly-once projections | Checkpoint and read-model rows in the same transaction | At-least-once + idempotent handlers | Same database makes it free. The ledger is also keyed by position (`INSERT OR IGNORE`) as belt and braces. |
| Projection independence | One checkpoint per projection | One shared checkpoint | Rebuilding the premium ledger doesn't stall the policy list. The cost: a projection can't read another's tables (the ledger keeps its own tiny `ledger_quotes` table). |
| Schema evolution | Upcasters on raw JSON (v1 → v2 → …), checked at startup for gaps | Rewriting old events; versioned CLR types | Events are immutable history. Upcasting keeps one CLR type per event and puts the history of the schema in one place. |
| Bitemporality | `recorded_at` on every event (transaction time) + effective dates inside events (valid time) | Separate history tables | "What did we know on 4 March?" is a filtered replay; "what cover applied on 4 March?" is `CoverOn(date)` over the cover segments. |
| Read-your-writes | Commands return their global position; list queries accept `minPosition` and wait (up to 3 s) | Synchronous projections in the command transaction | Keeps commands fast and projections decoupled; the client opts in only when it needs to. |
| Money | `long` pence, rounding half away from zero at each rating step | `decimal` pounds | Exact sums in SQL, no drift across pro-rata calculations, and the ledger reconciles to the penny (there is a test for it). |
| Auth | Hashed API keys with role policies | JWT | Back-office service-to-service API; the earlier projects in this repo show JWT. Keys are compared with `FixedTimeEquals`. |

## Business rules modelled

- **Rating:** buildings and contents base rates per £1,000, area band by postcode area, property type, age of
  build, flood risk, accidental damage loading, voluntary excess discount, no-claims discount, minimum premium,
  12% Insurance Premium Tax. Every step is stored on the quote event so a premium can be explained years later.
- **Underwriting:** declines above £1.5m buildings or £250k contents, below £50k buildings, and high flood-risk
  homes built from 2009 (outside Flood Re). Declines are recorded as events, not just refused.
- **Mid-term adjustments:** pro-rata on the gross premium difference for the days left in the term; charges
  under £5 are waived; no backdating more than 30 days or behind an earlier change.
- **Claims:** must fall on a day with cover (cover history segments), accidental damage only if it was covered on
  the loss date; settlement deducts the peril's compulsory excess plus the voluntary excess and caps at the sum insured.
- **Cancellation:** 14-day cooling-off gives a full pro-rata refund; after that a £30 admin fee; a paid claim in
  the term forfeits the refund; open claims block cancellation.
- **Renewal:** opens 30 days before expiry; sums insured index-linked by 4% and rounded up to the next £1,000;
  no-claims discount steps up by one year, or back by two after a paid claim.

## Known limitations and next steps

- Dates are taken as UTC calendar days. A real UK insurer would use Europe/London local dates (a policy bought
  at 00:30 BST belongs to that day, not the previous one).
- Expired policies with no renewal stay `Live` with no cover segment in force; a scheduled "lapse" process that
  emits a `PolicyLapsed` event would make that explicit.
- A cancellation that should take effect before a mid-term change is refused rather than handled by
  reversing and reapplying the change.
- The projection worker runs in-process. With several API instances you would run one projector (leader
  election or a separate worker service) and have the others only read.
- Snapshots are taken synchronously after the append; on a hot stream that adds a write to the request path.
  Moving it to the background worker is a small change.
- No GDPR erasure yet: personal data lives inside immutable events. The usual answer is crypto-shredding (encrypt
  personal fields per customer and delete the key).
