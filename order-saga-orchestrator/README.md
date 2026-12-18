# 🧾 Order Fulfilment Saga Orchestrator

A back-end service that takes an online shop's checkout through six steps owned by four different services (hold the stock, authorise the card, book the courier, capture the payment, commit the stock, send the confirmation email) **without a distributed transaction**. Each order is a durable **saga**: a state machine stored in SQLite that retries with backoff when a service is flaky, and **undoes what it has already done, in reverse order**, when a step fails for good or the customer cancels. Several orchestrator engines can share the database: they **lease** sagas, so a crashed engine's work is picked up by another one, and every downstream call carries an **idempotency key**, so a retried step never charges a card twice. A seeded chaos simulator places 5,000 checkouts, injects 503s, lost replies and engine crashes, and then audits every order against the participants' own records.

The shop is **Larkspur Home**, a fictional UK homeware retailer. Prices are in pounds.

## 🏛 Architecture

```mermaid
flowchart LR
    C[Shop front] -- "POST /orders<br/>Idempotency-Key" --> API[ASP.NET Core minimal API<br/>API-key auth, shop / ops roles]
    API --> OS[OrderService<br/>price from catalogue, validate]
    OS --> DB[(SQLite: sagas + timeline)]
    W1[Engine w0] & W2[Engine w1] & W3[Engine wN] -- "claim due sagas<br/>(lease, one UPDATE … RETURNING)" --> DB
    W1 --> M[SagaMachine<br/>pure state machine]
    W1 --> X[StepExecutor<br/>timeout → outcome]
    X -- "key = saga:step" --> INV[Inventory]
    X --> PAY[Payments]
    X --> CR[Courier]
    X --> NT[Notifications]
    INV & PAY & CR & NT --> PDB[(participant tables +<br/>idempotency records)]
    OPS[Ops] -- "/ops/stats, /ops/invariants,<br/>resume stuck" --> API
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, `BackgroundService` + `TimeProvider`, SQLite (Microsoft.Data.Sqlite, embedded migrations, partial indexes, `UPDATE … RETURNING` leases), `System.Diagnostics.Metrics`, xUnit + `WebApplicationFactory`

## 🧩 The problem

An order on a mid-sized UK web shop touches a stock system, a payment provider, a courier and an email service. None of them can join a database transaction with the others, and each of them fails in its own way:

* **Flaky calls.** A payment provider returns 503 under load. Retrying is right, but retrying at once and forever is not.
* **Lost replies.** The worst case: the courier *did* book the van, but the reply timed out. The orchestrator cannot tell "not done" from "done, reply lost". Retrying without care books two vans; giving up without care leaves a van booked for an order that never ships.
* **Crashes.** An orchestrator process dies after the card was authorised but before it wrote that down. Another process must carry on from the right place.
* **Business failures.** Out of stock, card declined, a postcode the courier does not serve. Anything already done (stock held, card authorised) must be undone.
* **Cancellations** that arrive while a step is in flight.
* **A point of no return.** Once the payment is captured, the order cannot be "undone" by the system any more; it can only go forward (or be refunded by a person).

The question: **can we guarantee that every order ends either fully done or fully undone, with no double charges and no lost stock, under all of the above?** The chaos run below says yes for 5,000 orders with over 3,400 injected faults, and the invariant audit is part of the test suite.

## ✨ Features

* **Saga state machine as a pure function** (`SagaMachine`): every decision (retry, back off, compensate, go stuck) is made from state + outcome, with no clock and no I/O, so each subtle case has a unit test.
* **The three kinds of saga step** (Garcia-Molina and Salem, 1987): *compensatable* steps before the pivot, one *pivot* (capture payment), *retriable* steps after it. The definition is validated at start-up.
* **Four outcome kinds**: Succeeded, Transient (definitely not applied), Permanent (definitely not applied, never will be) and **Unknown** (may have been applied). Unknown is handled differently from Transient everywhere it matters.
* **Compensation in reverse order**, idempotent, retried with backoff; undoing a step that never ran is a safe no-op.
* **Capped exponential backoff with deterministic jitter** (seeded by saga id and attempt, so tests repeat exactly).
* **Leases for multi-engine safety**: one `UPDATE … WHERE id IN (SELECT … LIMIT n) RETURNING` claims a batch atomically; saves are fenced on the lease owner, so an engine whose lease expired cannot overwrite the engine that took over.
* **Idempotent participants**: each writes its effect and an idempotency record in one `BEGIN IMMEDIATE` transaction, so the second try of a step returns the first try's answer.
* **Idempotent checkout API**: `Idempotency-Key` header; replaying the same key returns the original order (200), reusing it for a different basket is a 409.
* **Cancellation** before the pivot (the saga then compensates), refused with a clear 409 from the pivot on.
* **Stuck sagas and operator resume**: when automation runs out of safe options (the capture's outcome is unknown after six tries, an email server is down for good), the saga stops in `Stuck` with a reason, and `POST /ops/sagas/{id}/resume` restarts it with a fresh budget (fenced on version, so two operators cannot both resume).
* **Timeline per order**: every try, outcome, decision, engine and duration.
* **Invariant audit** (`/ops/invariants`): nine SQL checks across the orchestrator's and participants' tables.
* **Server-side pricing**: the client sends SKUs and quantities only; prices come from the catalogue; free delivery from £50, otherwise £3.95; UK postcode validation and normalisation; field-level problem details on errors.
* **Metrics**: per-action counters and p50/p95 latency, published through a `System.Diagnostics.Metrics` meter as well as `/ops/stats`.
* **Chaos simulator** (`sagasim`): seeded baskets, fault rates, crash rate and cancellation rate on the command line; a manual clock covers minutes of backoff in milliseconds.

## 🚀 Quick start

```bash
cd order-saga-orchestrator
dotnet restore
dotnet build -c Release

# The chaos run (exit code 1 if any invariant is broken)
dotnet run -c Release --project src/OrderSaga.Sim -- --orders 5000 --workers 4 --seed 42

# The API (the appsettings turn on 5% 503s and 2% lost replies so you can watch retries)
dotnet run -c Release --project src/OrderSaga.Api --urls http://localhost:5094
curl -X POST localhost:5094/orders -H 'X-Api-Key: demo-shop-key' -H 'Idempotency-Key: chk-7Q2' \
  -H 'Content-Type: application/json' \
  -d '{"customerId":"cust-01842","lines":[{"sku":"LH-THROW-WOOL","quantity":1},{"sku":"LH-CANDLE-FIG","quantity":2}],"deliveryPostcode":"ls6 2ab","paymentToken":"tok_4f9e"}'
curl localhost:5094/orders/<id>/timeline -H 'X-Api-Key: demo-shop-key'
curl localhost:5094/ops/invariants -H 'X-Api-Key: demo-ops-key'
```

The demo API keys (`demo-shop-key`, `demo-ops-key`) are stored only as SHA-256 hashes in `appsettings.json`. OpenAPI is at `/openapi/v1.json`.

## 📟 Example output

Real output from `sagasim --orders 5000 --workers 4 --seed 42` on an Apple-silicon Mac (Release build):

```text
Chaos run: 5,000 orders, 4 engines, seed 42
  faults: 503 rate 8 %, lost-reply rate 4 %, crash-after-step 1 %, cancel 4 %

  Compensated    1,426  28.5 %
  Completed      3,574  71.5 %

  Why orders were unwound:
    out of stock                993
    card declined               161
    postcode not served         137
    cancelled by customer       130
    over fraud ceiling            4
    retries exhausted             1

  action                   tries      ok    503  unknown  refused   p50 ms   p95 ms
  AuthorisePayment         4,461   3,740    374      181      166     0.06     0.10
  BookCourier              4,223   3,616    313      157      137     0.06     0.10
  CapturePayment           4,054   3,603    290      161        0     0.05     0.08
  CommitStock              4,098   3,617    338      143        0     0.06     0.10
  ReserveStock             5,601   3,930    460      207    1,004     0.07     0.15
  SendConfirmation         4,081   3,614    337      130        0     0.05     0.08
  UndoAuthorisePayment       179     155     15        9        0     0.06     0.09
  UndoBookCourier              7       5      1        1        0     0.04     0.52
  UndoReserveStock           492     436     38       18        0     0.08     0.12

  injected: 2,166 x 503, 1,007 lost replies (applied, reply dropped), 258 engine crashes
  cancellations: 130 accepted, 68 refused (already at payment capture or finished)
  leases lost: 0; rounds: 516; simulated time 1.1 min
  wall time 11.48s = 435 sagas/s, 2,368 step tries/s

  invariants: all hold across 5,000 finished sagas
```

Over 1,000 replies were lost *after* the participant had committed, and 258 engines "died" between a step and its save. Every one of the 5,000 orders still ended either fully done (one captured payment of the right amount, one booked shipment, stock committed, exactly one email) or fully undone (authorisation voided, shipment cancelled, stock released). The out-of-stock share is high on purpose: the catalogue has a few scarce lines (18 wall clocks, 36 dining chairs) that sell out during the run.

A live API call, then the timeline of an order to a Belfast postcode, which the courier does not serve:

```text
POST /orders  →  HTTP 202  {"id":"03204bff-…","status":"Running","currentAction":"ReserveStock","total":"£137.00",…}

Start                  try 0  None       -> run ReserveStock           total £125.00
ReserveStock           try 1  Succeeded  -> run AuthorisePayment
AuthorisePayment       try 1  Succeeded  -> run BookCourier
BookCourier            try 1  Permanent  -> undo AuthorisePayment      No courier service to BT postcodes
UndoAuthorisePayment   try 1  Succeeded  -> undo ReserveStock
UndoReserveStock       try 1  Succeeded  -> Compensated

POST /orders/03204bff-…/cancel  →  HTTP 409  "The order is already Completed."
GET /ops/invariants             →  {"sagasChecked":22,"violations":[],"holds":true}
```

### Two bugs the chaos run found

Both were caught by the invariant audit, not by the hand-written unit tests, and both are now regression tests:

1. **"No recorded tries" does not mean "not done".** Cancellation first undid only the steps *before* the current one when the current step had zero recorded attempts. But an engine can run a step and die before saving, which leaves no record. The audit found held stock and live card authorisations on cancelled orders. Fix: the current step is always in the undo set (undo is idempotent, so undoing a step that never ran is harmless).
2. **The ambiguity flag was not sticky.** A capture that once returned Unknown and then five 503s was treated as "definitely never captured" and unwound. Fix: once any try of a step is ambiguous, it stays ambiguous, and an ambiguous pivot goes to `Stuck` for a person, not to compensation.

### Scaling with engines (honest result)

Same chaos settings, 3,000 orders, one shared SQLite file:

| Engines | Wall time | Sagas/s | Step tries/s | Invariants |
|---:|---:|---:|---:|---|
| 1 | 3.25 s | 923 | 5,105 | all hold |
| 2 | 3.91 s | 767 | 4,228 | all hold |
| 4 | 7.24 s | 414 | 2,282 | all hold |
| 8 | 18.13 s | 165 | 916 | all hold |

More engines are **slower** here: SQLite allows one writer at a time, and every step is three short write transactions (claim, participant effect, save), so extra engines mostly wait on the write lock. Multiple engines buy **availability** (a dead engine's sagas are recovered), not throughput, on this storage. On PostgreSQL the claim would be `SELECT … FOR UPDATE SKIP LOCKED` and the participants would be separate databases, which is where the throughput would come from. See the architecture notes.

## 🏗 Project structure

```text
order-saga-orchestrator/
├── OrderSaga.slnx
├── src/
│   ├── OrderSaga.Domain/            # pure: no I/O, no packages
│   │   ├── SagaMachine.cs           # the state machine: outcomes → decisions
│   │   ├── SagaDefinition.cs        # step kinds, pivot validation, backoff, FNV hashing
│   │   └── Orders.cs                # basket validation, server-side pricing, UK postcodes
│   ├── OrderSaga.Application/
│   │   ├── Engine/                  # SagaEngine (claim → run → save), StepExecutor, SagaWorker, EngineMetrics
│   │   ├── Participants/            # inventory, payments, courier, notifications + FaultInjector
│   │   ├── Persistence/             # Database (migrations), SagaStore (leases, fenced saves), SQL migrations
│   │   ├── Services/                # OrderService, Catalogue, InvariantChecker
│   │   └── SagaRuntime.cs           # hand-wired runtime + ManualClock for the simulator and tests
│   ├── OrderSaga.Api/               # minimal API, API-key auth, problem details
│   └── OrderSaga.Sim/               # sagasim: seeded chaos run and report
├── tests/OrderSaga.Tests/           # 67 xUnit tests
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

* **Distributed-systems correctness**: sagas with compensation, a pivot step, idempotency keys end to end, at-least-once delivery made safe, and reasoning about the "unknown outcome" case that most designs gloss over.
* **Concurrency control in a relational database**: atomic batch claims with `UPDATE … RETURNING`, lease expiry for crash recovery, saves fenced on lease ownership, optimistic version checks for operator actions, `BEGIN IMMEDIATE` to serialise duplicate tries.
* **Testing strategy**: a pure state machine tested case by case, integration tests over a real SQLite file, API tests with `WebApplicationFactory`, and a seeded chaos run whose invariant audit found two real bugs.
* **Production API craft**: idempotent POST, problem details with field errors, role-based access, health checks, OpenAPI, options validation at start-up, structured logging with source-generated `LoggerMessage`, metrics through `System.Diagnostics.Metrics`.
* **Honest performance work**: measured scaling, explained why it goes the wrong way on SQLite, and what would change it.

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release
```

67 tests: the state machine (every transition, cancellation window, ambiguity, resume), saga definition validation and backoff bounds, pricing and postcodes, the engine over SQLite (crash and lease recovery, lost replies, exclusive claims, fenced saves, concurrency with four engines, cancellation, out of stock, unserved postcodes, timeouts, operator resume), two seeded chaos runs with the invariant audit, and the HTTP API end to end.

## 📄 License

MIT. See [LICENSE](LICENSE). Larkspur Home and all customers in this project are fictional.
