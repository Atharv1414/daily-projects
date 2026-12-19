# Architecture

```mermaid
flowchart LR
    subgraph Browser["web/ (React 19, Vite, SCSS)"]
        Pages[Home · Check · Area · Build · How it works]
        BC[businessCase.js<br/>pledge preview]
        Pages --> BC
    end
    subgraph API["api/ (FastAPI)"]
        Routes[app.py routes<br/>request id, JSON logs, rate limits]
        Pledges[pledges.py<br/>one transaction per pledge]
        Stats[stats.py<br/>window-function read models]
        Domain[domain.py<br/>plans, vouchers, thresholds]
        Routes --> Pledges --> Domain
        Routes --> Stats
    end
    DB[(MySQL 8.4<br/>or SQLite)]
    Contract[[contract/contract.json<br/>rules, examples, recorded responses]]
    Pages -- /api --> Routes
    Pledges --> DB
    Stats --> DB
    Domain -. examples .-> Contract
    Routes -. recorded .-> Contract
    Contract -. replayed in tests .-> Browser
```

## The pledge transaction

```mermaid
sequenceDiagram
    participant W as Web
    participant A as API
    participant D as MySQL
    W->>A: POST /api/pledges (Idempotency-Key)
    A->>D: key already stored? (replay if so)
    A->>D: BEGIN
    A->>D: INSERT pledge (UNIQUE active_premise_id)
    A->>D: UPDATE areas SET pledged_count = pledged_count + 1, ...
    A->>D: SELECT area ... FOR UPDATE
    Note over A: both thresholds met and status = gathering?
    A->>D: UPDATE build_months SET booked = booked + 1 WHERE booked < capacity
    A->>D: UPDATE areas SET status = 'confirmed' WHERE status = 'gathering'
    A->>D: INSERT area_events (UNIQUE area_id, kind)
    A->>D: INSERT idempotency_keys
    A->>D: COMMIT
    A-->>W: 201 reference, withdraw code, triggered_build
```

## Design decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| One pledge per address | `UNIQUE(active_premise_id)`, NULL once withdrawn | Check in Python first; partial unique index | A read-then-insert check races. MySQL has no partial indexes, but both MySQL and SQLite allow many NULLs in a unique index, so withdrawn pledges stay as history without blocking a new one. |
| Area totals | Running counters updated with `n = n + 1` in the pledge transaction | Aggregate the pledges table on every read | Reads (map, league, area pages) outnumber writes by orders of magnitude; counters make them O(areas). The risk is drift, so `/api/staff/reconcile` re-aggregates and a test checks it after a mix of pledges and withdrawals. |
| Build trigger | Row lock on the area, then `UPDATE ... WHERE status = 'gathering'` and a unique event row | A background job that scans areas | The person whose pledge tips the area is told at once ("You tipped it"), and the conditional update plus the unique event make it exactly-once even with concurrent pledges (proved by a MySQL test with six racing threads). |
| Crew capacity | `UPDATE build_months SET booked = booked + 1 WHERE booked < capacity`, earliest month first | `SELECT` then `UPDATE` | The conditional update cannot overbook; a CHECK constraint is the backstop. |
| Idempotency | Key + request fingerprint stored in the same transaction | Client-side "disable the button" only | A retried POST after a timeout must not create a second pledge. A reused key with a different body is a 409, not a silent replay. |
| Withdraw codes | Six Crockford characters, stored only as HMAC-SHA256 | Accounts and passwords | Residents should not need an account to pledge. A database leak does not let anyone withdraw other people's pledges. |
| Withdrawals after confirmation | Area stays confirmed | Revert to gathering | Crews and wayleaves are booked; un-booking on one withdrawal would make the schedule flap. |
| Shared contract | One JSON file: rules, worked examples and responses recorded from the real API | OpenAPI-generated client | The web mirrors one piece of business logic (the pledge preview). The examples are checked by both test suites, and an API test fails if the recorded responses are stale, so the two sides cannot drift. |
| Database portability | SQLAlchemy Core + window functions both engines support | MySQL-only SQL | Developers and CI run fast on SQLite; the MySQL-only behaviour (row locks, races, `EXPLAIN`) is tested separately against a throwaway MySQL 8.4. |
| Front end | Hand-written router, no UI kit, SVG map | React Router, a component library, a map library | Five pages do not need a router dependency; the town map is eight polygons, and drawing it lets the "fibre strand" idea be the centre of the design. |

## Known limitations

- Rate limiting and the staff lockout are in-process: right for one API instance, not for several behind a load balancer (they would move to Redis or the database).
- Staff auth is a single shared PIN for the demo; a real co-op would use named staff accounts with SSO.
- No email is actually sent; the withdraw code is shown once on screen.
- The map is a stylised diagram, not geographic; street lines are approximate.
- Build months are a simple capacity count; real civils planning depends on wayleaves, road-closure permits and weather.

## Next steps

1. An outbox table so "area confirmed" events can notify pledgers by email exactly once.
2. Named staff accounts with roles (field team vs finance) and an audit log.
3. A what-if view for the co-op board: change the thresholds and see which areas would build.
4. Load test with many concurrent pledges against MySQL to size the connection pool.
