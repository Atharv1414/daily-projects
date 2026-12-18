# Architecture

## Overview

```mermaid
flowchart TB
    subgraph API["OrderSaga.Api"]
        EP[Minimal API endpoints] --> AUTH[API-key handler<br/>shop / ops roles]
        EP --> ERR[ErrorHandler → problem details]
    end
    subgraph APP["OrderSaga.Application"]
        OS[OrderService] --> ST[SagaStore]
        WK[SagaWorker<br/>N claim loops] --> EN[SagaEngine]
        EN --> ST
        EN --> EX[StepExecutor]
        EX --> P1[InventoryService]
        EX --> P2[PaymentService]
        EX --> P3[CourierService]
        EX --> P4[NotificationService]
        P1 & P2 & P3 & P4 --> FI[FaultInjector]
        IC[InvariantChecker]
    end
    subgraph DOM["OrderSaga.Domain (pure)"]
        SM[SagaMachine] --- SD[SagaDefinition<br/>steps, pivot, backoff]
        PR[OrderPricing]
    end
    EP --> OS
    OS --> PR
    EN --> SM
    ST --> DB[(SQLite file)]
    P1 & P2 & P3 & P4 --> DB
    IC --> DB
```

### One step, end to end

```mermaid
sequenceDiagram
    participant E as Engine
    participant DB as sagas table
    participant P as Participant
    E->>DB: UPDATE … SET lease_owner=E, lease_until=now+30s<br/>WHERE due AND lease free … RETURNING
    E->>E: SagaMachine.ApplyCancellation (if flagged)
    E->>P: Execute(step, key = saga:step, attempt)
    Note over P: BEGIN IMMEDIATE<br/>lookup key → replay stored answer<br/>else apply + record key<br/>COMMIT
    P-->>E: Succeeded / Transient / Permanent<br/>(or timeout / lost reply → Unknown)
    E->>E: SagaMachine.Apply(state, outcome, now)
    E->>DB: UPDATE … WHERE id AND lease_owner=E<br/>+ INSERT timeline row (one transaction)
```

## The saga

| # | Step | Kind | Undo | Tries | Timeout |
|---|---|---|---|---:|---:|
| 0 | ReserveStock | compensatable | release held stock | 5 | 2 s |
| 1 | AuthorisePayment | compensatable | void the authorisation | 5 | 5 s |
| 2 | BookCourier | compensatable | cancel the booking | 5 | 3 s |
| 3 | CapturePayment | **pivot** | none (refund is a person's job) | 6 | 5 s |
| 4 | CommitStock | retriable | none | 12 | 2 s |
| 5 | SendConfirmation | retriable | none | 12 | 2 s |

Ordering is a business decision as much as a technical one: the cheap, likely-to-fail checks (stock, card) come first, the courier booking (which costs a little to cancel) comes after the card is authorised, and the money moves (capture) only once everything that could still fail has succeeded. After capture, the remaining steps are internal and can always eventually be made to work.

### Decision table (`SagaMachine`)

| State | Outcome | Decision |
|---|---|---|
| Running, step *i* | Succeeded | next step, or Completed after the last |
| Running, *i* ≤ pivot | Permanent | compensate from *i − 1* (this try definitely did nothing) |
| Running, *i* > pivot | Permanent | Stuck (no way back) |
| Running | Transient / Unknown, tries left | back off and retry; Unknown marks the step ambiguous (sticky) |
| Running, compensatable, out of tries | any | compensate **from *i*** (some try may have applied) |
| Running, pivot, out of tries, never ambiguous | — | compensate from *i − 1* |
| Running, pivot, out of tries, ambiguous | — | Stuck: the card may have been charged |
| Running, retriable, out of tries | — | Stuck |
| Compensating, step *i* | Succeeded | undo the previous compensatable step, or Compensated |
| Compensating | Permanent | Stuck (e.g. void refused because the payment was captured) |
| Compensating | Transient / Unknown | back off, up to 12 tries, then Stuck |
| Running, *i* < pivot, cancel flagged | — | compensate **from *i*** |
| Stuck | operator resume | back to Running or Compensating at the same step, attempts reset |

## Key design decisions and trade-offs

### 1. Orchestration, not choreography
*Chosen:* a central orchestrator owns the saga state and calls each participant.
*Rejected:* choreography (services react to each other's events). It has no single place to answer "where is order X and why", compensation logic is spread across services, and adding a step means changing several services. Orchestration costs a central component, which the leases make safe to run more than one of.

### 2. A pure state machine
Every decision lives in `SagaMachine`, which takes state + outcome + time and returns the new state and a timeline event. The engine only claims, calls and saves. That split is what made the two chaos-found bugs easy to fix and pin with unit tests: the machine is 20-odd lines per case, with no database in the way.

### 3. "Unknown" is its own outcome
Timeouts and lost replies are not "failures": the participant may have applied the step. Treating them as transient is correct for *retry* (the idempotency key makes the retry safe), but wrong for *giving up*. On give-up an ambiguous compensatable step is undone (undo is idempotent), and an ambiguous pivot goes to a person. The alternative, a query API on every participant ("did saga X's capture happen?"), is better where providers offer it; it would slot in as a reconciliation step before `Stuck`.

### 4. Idempotency at the participant, keyed by saga and step
Every retry of a step uses the same key (`{saga}:{step}`), and compensation uses `{saga}:{step}:undo`. The participant records the answer in the same transaction as the effect, under `BEGIN IMMEDIATE` so two concurrent tries with one key serialise rather than both applying. Only definite answers (success, permanent refusal) are recorded; a transient refusal must be re-evaluated next time.
*Rejected:* deduplicating in the orchestrator. It cannot work, because the orchestrator is exactly the component that does not know whether the call landed.

### 5. Leases with a fenced save, rather than locks
A claim is one `UPDATE … WHERE id IN (SELECT … ORDER BY next_attempt_at LIMIT n) RETURNING`: atomic in SQLite, no read-then-write gap. A save is `UPDATE … WHERE id = $id AND lease_owner = $me`; if another engine took over after our lease expired, our result is discarded and their retry replays the participant's stored answer. The save never writes `cancel_requested`, so a cancellation that arrives mid-step is not overwritten.
*Trade-off:* a crashed engine's sagas wait for the lease (30 s by default). A shorter lease recovers faster but risks a slow step outliving its lease, which is safe (fenced) but wasteful.

### 6. Cancellation only strictly before the pivot
The first version allowed cancellation "at the pivot, before any recorded capture try". Chaos runs showed that an engine can capture and die before recording the try, so that window was not real; those sagas ended `Stuck` with "void refused: payment already captured". Now cancellation is refused from the pivot on, with a 409 telling the customer to return the goods instead.

### 7. SQLite for everything
One file holds the orchestrator's tables and the participants' tables (each participant touches only its own). This keeps the project runnable from a fresh clone with no servers and lets the invariant audit join across "services". The cost is throughput: SQLite has one writer, and the scaling table in the README shows more engines going slower. The design does not depend on SQLite: on PostgreSQL the claim becomes `FOR UPDATE SKIP LOCKED`, participants become separate services with their own databases, and the fencing logic is unchanged.

### 8. A manual clock for the simulator and tests
Backoff of up to 30 s and leases of 30 s would make a chaos run of 5,000 orders take hours in real time. Everything time-dependent goes through `TimeProvider`; the simulator jumps a `ManualClock` forward when nothing is due. The hosted API uses the system clock.

### 9. Deterministic faults and jitter
Fault decisions and jitter come from FNV-1a with a MurmurHash3 finaliser over (seed, service, key, attempt). Results are therefore repeatable regardless of how the engines interleave, and each retry rolls fresh dice. (Plain FNV-1a's high bits mixed badly for keys differing only in a trailing number, which showed up as cancellation rates far from the configured 4%; the finaliser fixed that.)

## Data model

* `sagas`: state (`status`, `step_index`, `attempt`, `next_attempt_at`, `data_json`), the order snapshot, `idempotency_key` (unique) with a request hash, lease columns and a version. A **partial index** on `next_attempt_at WHERE status IN ('Running','Compensating')` keeps the claim query fast as finished sagas accumulate.
* `saga_events`: append-only timeline, one row per decision, with engine and duration.
* Participants: `stock` (with `opening`, `on_hand`, `reserved` and `CHECK (reserved <= on_hand)`), `reservations`, `payments` (one per saga, unique), `shipments` (one per saga, unique), `emails`, and the shared `participant_requests` idempotency table.
* Migrations are embedded SQL files (`V001__sagas.sql`, `V002__participants.sql`) applied in order, each in a transaction, recorded in `schema_version`.

## Invariants audited

For finished sagas: a completed order has exactly one captured payment of the order total, a booked shipment, all reservations committed and exactly one email; a compensated order has no captured or live payment, no live shipment, and no held or committed stock. Globally: `stock.reserved` equals the sum of held reservations, `on_hand = opening − committed`, and no saga applied any step twice.

## Known limitations and next steps

* **Refunds** are not modelled: an order stuck after capture needs a person. A refund saga (its own orchestration) would be the next piece.
* **Reconciliation** of Unknown outcomes by querying the participant ("what happened to key X?") before going `Stuck`.
* **Throughput**: move to PostgreSQL with `SKIP LOCKED`, and claim in a way that spreads sagas evenly across engines.
* **Saga versioning**: in-flight sagas are tied to the step list by index; changing the definition needs a versioned definition per saga.
* **Outbox for the API**: placing an order and starting its saga are already one row insert, but notifying the shop front of completion (webhooks) would need an outbox.
* **Fault model**: participants share one SQLite file, so a real network partition between them is not simulated.
