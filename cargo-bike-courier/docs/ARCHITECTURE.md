# Architecture

```mermaid
sequenceDiagram
    participant S as Sender (browser)
    participant W as web/ (React)
    participant A as api/ (FastAPI)
    participant DB as MySQL
    S->>W: picks places, size, weight
    W->>W: route + price from pricing.js (no network)
    W->>A: GET /api/slots?date&size
    A->>DB: INSERT IGNORE missing slots, SELECT remaining
    S->>W: Book
    W->>A: POST /api/jobs + Idempotency-Key
    A->>DB: UPDATE slots SET booked=booked+1 WHERE booked<capacity
    A->>DB: INSERT job (unique key), INSERT event
    A-->>W: 201 job (or 200 replay, 409 full)
    Note over A,DB: Riders: SELECT riders FOR UPDATE, then<br/>SELECT jobs … FOR UPDATE SKIP LOCKED, conditional UPDATE
```

## Key decisions and trade-offs

### 1. Route by effort, show the shortest too
Couriers care about climbing, so routes minimise `length × surface factor + 12 × climb`. Edges are directed because only the uphill direction is charged. The weight of 12 is a judgement call, close to the ratio cyclists use for "a metre up is worth this much flat". It is a contract value, so changing it changes the Python and the JavaScript together. *Rejected:* minimising climb alone, which produces absurd detours. Distance alone defeats the product's point.

### 2. Price in both places, from one contract
The quote must update on every keystroke, so it is computed in the browser and not over the network. The risk is drift between the client and the server. `contract/contract.json` is written by the API (map, tariff, 12 price cases with expected routes and prices, and recorded responses). The web app imports only `network` and `tariff` (Vite tree-shakes JSON named exports, and the recorded responses were checked to be absent from the bundle), and Vitest replays every case. The API stays authoritative: bookings are re-priced server side and stored. *Rejected:* a `/quote` call on every change (latency and failure modes), or WebAssembly-compiled Python (heavy for 80 lines of arithmetic).

### 3. Capacity with a conditional UPDATE, not a lock or a counter table read
`UPDATE slots SET booked = booked + 1 WHERE id = ? AND booked < capacity` is atomic on both MySQL and SQLite, holds the row lock only for the statement, and needs no retry loop. `CHECK (booked <= capacity)` is the backstop for any code path that forgets. *Rejected:* `SELECT … FOR UPDATE` then `UPDATE` (two round trips under a lock), and `COUNT(*)` of jobs (a race and a scan).

### 4. Idempotency keys bound to the request body
A key alone would let a buggy client reuse one for a different parcel and get the wrong job back. Storing a SHA-256 of the canonical request makes reuse with a different body a 422. Two racing requests with the same key: the unique index lets one insert win, and the loser's transaction (including its slot reservation) rolls back, then it returns the winner's job.

### 5. SKIP LOCKED for the board, with a rider row lock first
At peak every rider calls `claim-next` at once. `FOR UPDATE SKIP LOCKED` lets each transaction take a different job without queueing. Locking the rider's own row first serialises one rider's taps, which makes "at most three in hand" a safe count-then-claim. On SQLite the lock clauses are not rendered; the conditional `UPDATE … WHERE status='booked'` keeps it correct and a retry covers the lost race. The real-MySQL tests prove no job is handed out twice.

### 6. A state machine in SQL
Transitions are `UPDATE jobs … WHERE id=? AND rider_id=? AND status IN (allowed previous)`. When it touches no row, the job is read again to return a precise 403 or 409. Every change appends to `job_events`, which drives the tracking timeline. `CHECK (status in ('booked','cancelled') or rider_id is not null)` prevents orphaned claimed jobs.

### 7. Stateless HMAC tokens, PBKDF2 PINs, in-memory lockout
Enough for a rider app on one API process. The lockout counter is per process, so with several replicas it should move to Redis or the database (see limitations).

### 8. Naive local times
Kelderby runs in one time zone and slots are wall-clock hours, so times are stored as naive Europe/London local times and the browser parses them as local. *Trade-off:* the two-hour slot that spans the October clock change would be ambiguous. Storing UTC plus a zone would fix it at the cost of conversions everywhere.

### 9. A tiny router instead of a routing library
There are six routes. A 50-line History API router with focus management keeps the bundle and the abstraction count down. The bundle is dominated by `motion` and `gsap`, which the two React Bits components need.

## Data model

`riders` 1─* `jobs` *─1 `slots`, and `jobs` 1─* `job_events`. Indexes: `(status, slot_id)` for the board, `(rider_id, status)` for "in your bag" and the three-job rule, and `(delivered_at)` for stats. They were added in migration 2, as they would have been after launch.

## Known limitations and next steps

- No payments: bookings are invoiced (demo). A real launch needs a payment provider and refunds on cancellation.
- The login lockout is per process. A shared store is needed with more than one API replica.
- Slots are fixed at 08:00-18:00, Monday to Saturday, with constant capacity. Rider rotas should drive capacity.
- Real-time tracking is a page refresh. Server-sent events from `job_events` would push status changes.
- The map is invented and small (14 places). A real city needs OSM data with elevation and contraction hierarchies, not an O(n²) sort-based Dijkstra.
- Naive local times (see 8).
