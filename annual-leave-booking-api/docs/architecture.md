# Architecture

## Layers

```mermaid
flowchart LR
    C[Client: staff app, manager inbox, HR tools] -->|X-API-Key| A[api.py<br/>FastAPI routes, auth, errors]
    A --> S[services.py<br/>submit, approve, cancel, cover check,<br/>balances, year-end close, leaver settlement]
    S --> E[entitlement.py<br/>statutory minimum, pro-rata,<br/>carry-over, daily rate]
    S --> W[workdays.py<br/>bank holidays, patterns, half days]
    S --> M[models.py<br/>SQLAlchemy 2.0]
    M --> D[(SQLite<br/>BEGIN IMMEDIATE)]
    SIM[simulation.py<br/>seeded leave year] --> S
```

* **`workdays.py` and `entitlement.py` are pure.** No database, no clock. Every UK rule can be
  tested with plain values, and the API, the simulation and the tests all share them.
* **`services.py` owns the business rules.** Routes only parse input, call one service function
  and shape the output, so the same rules run in the simulation without HTTP.
* **Errors carry a stable code.** `DomainError` subclasses map to 404, 403, 409 or 422 with a body
  like `{"error": {"code": "below_minimum_cover", "message": "...", "details": {...}}}`, so a client
  can branch on `code` rather than parse English.

## Leave request lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: submit (dates, balance, overlap checked)
    pending --> approved: manager or HR (cover checked)
    pending --> rejected: manager or HR (reason required)
    pending --> cancelled: employee or HR
    approved --> cancelled: employee before it starts, HR any time
    rejected --> [*]
    cancelled --> [*]
```

## Decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| Bank holidays inside the allowance, deducted on working days | Fair to part-timers: someone who works Mondays would otherwise get more paid holiday than someone who works Fridays | Balances show a `bank_holidays` line that staff need explaining once |
| Allowances round **up** to the nearest half day | Rounding down can take a part-timer below the statutory minimum | Slightly generous to the employee |
| Pending requests count against the balance | Stops people booking the same days twice while waiting for a decision | A slow manager can hold days hostage; a pending request is still unused at year end |
| Half a day off counts as away for cover | Being short in the afternoon is still being short | Can refuse leave a manager might have allowed |
| HR can override cover, but must give a reason | Real desks sometimes bring in agency cover | The override and reason are stored on the request and in the audit log |
| Leave approved after its year is closed comes out of the carry-over | The close carries the days of undecided requests forward, so approving one later would count them in both years. Days that would have been forfeited are used first | Refused with `409 carry_over_already_used` if the days are already booked in the new year. Cancelling leave in a closed year does not add to the carry-over; HR runs the close again |
| `BEGIN IMMEDIATE` on every SQLite transaction | The cover check reads the team's leave and then writes an approval. Taking the write lock first means two simultaneous approvals run one after the other (see `tests/test_concurrency.py`) | Requests that use the database run one at a time, reads included. That is fine for an HR system; on PostgreSQL this would be `SELECT ... FOR UPDATE` on the team row |
| Requests queue for the database on the event loop (`database_turn` in `api.py`) | FastAPI runs these routes on 40 worker threads. If requests waited inside `BEGIN IMMEDIATE`, a larger burst would take every thread, the request holding the lock could not finish, and the rest would time out | One more dependency to understand, and only useful because SQLite has a single writer |
| The transaction commits before the response is sent | FastAPI normally runs the code after a dependency's `yield` once the response has gone, so a failed save would look like a success | Needs `scope="function"`, so FastAPI 0.121 or later |
| API keys hashed with SHA-256 | Keys are 32 random bytes, so there is nothing to brute-force and a slow password hash adds nothing | Keys cannot be shown again. HR replaces a lost key, which stops the old one working |
| Requests cannot cross 31 December | Each request belongs to exactly one leave year's balance | Someone off over New Year books two requests |
| Calendar-day pro-rata for starters and leavers | Simple and easy to explain, and accepted practice for accrual | Differs by a fraction of a day from a working-day method |

## Not included

* Leave years that start in April (the code assumes January to December).
* Bank holidays for Scotland and Northern Ireland (England and Wales only, 2025 to 2028).
* Sickness, parental leave, TOIL and other absence types.
* The 52-week average holiday pay rule for variable hours: the daily rate here is basic salary only.
