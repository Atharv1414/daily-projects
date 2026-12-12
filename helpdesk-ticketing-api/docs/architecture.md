# Architecture

## Layers

```mermaid
flowchart LR
    Client[Portal / agent console] -->|JSON, Bearer JWT, If-Match| Routers
    subgraph api [api/]
      Routers[auth.py · tickets.py · admin.py] --> Deps[deps.py<br/>session, clock, current_user, If-Match]
    end
    Routers --> Services[services.py<br/>workflow rules, routing, comments]
    Services --> SLA[sla.py<br/>priority matrix, targets, status]
    SLA --> Cal[business_hours.py<br/>BusinessCalendar · AlwaysOpenCalendar]
    Services --> Workflow[workflow.py<br/>state machine]
    Services --> ORM[models.py<br/>SQLAlchemy 2.0] --> DB[(SQLite)]
    Reports[reports.py] --> SLA
    Reports --> ORM
```

* **Routers** only parse input, call one service function and serialise. They never contain rules.
* **Services** receive `now` as an argument. Nothing below the HTTP layer reads the system clock, so every
  SLA rule can be tested at 16:45 on a Friday or on Christmas Eve.
* **Calendars** are pure functions over aware datetimes and have no database dependency.

## Ticket lifecycle

```mermaid
stateDiagram-v2
    [*] --> new
    new --> open: assigned (auto or manual)
    open --> pending_customer: agent asks a question (clock stops)
    pending_customer --> open: customer replies (clock restarts)
    open --> resolved: agent, note required
    pending_customer --> resolved
    resolved --> open: requester reopens (within 5 business days)
    resolved --> closed: requester confirms, or nightly auto-close
    closed --> [*]
```

| Who | May do |
|---|---|
| Requester | Raise tickets, comment publicly on their own, reopen or close their own resolved ticket |
| Agent | Everything on the state machine, internal notes, change priority, reassign, read the audit trail and reports |
| Admin | Agent rights, plus create agents and run auto-close |

## SLA model

| Priority | From impact x urgency | First response | Resolution | Calendar |
|---|---|---|---|---|
| P1 | high x high | 15 min | 4 h | 24x7 |
| P2 | high x medium, medium x high | 1 h | 8 h | business |
| P3 | high x low, medium x medium, low x high | 4 h | 3 days (25.5 h) | business |
| P4 | medium x low, low x medium, low x low | 1 day (8.5 h) | 5 days (42.5 h) | business |

Business hours are 09:00 to 17:30 Europe/London, Monday to Friday, excluding England and Wales bank
holidays (including substitute days such as Monday 28 December 2026).

**How the pause works.** The ticket stores `paused_at` while it waits on the customer. When the clock
restarts, the length of the pause is added to two counters at once: `paused_business_minutes` and
`paused_clock_minutes`. The resolution due date is always recalculated from scratch:

```
resolution_due = calendar(priority).add_minutes(created_at, target + paused_minutes[calendar])
```

Keeping both counters means a later priority change (say P3 to P1, which moves from the business calendar
to 24x7) still gives the right answer without replaying the history.

**Status rules.** `met` and `breached` are final once the outcome is known. An open ticket is `at_risk` when
less than 25% of its resolution target is left, and `paused` while waiting on the customer. A ticket that was
already overdue when it was paused stays `breached`. Reports leave tickets that are still inside their
window out of the percentages, so a burst of new tickets does not flatter compliance.

## Routing

On creation a ticket goes to the team that owns its category (`access` to identity, `hardware` to desktop,
`software` to applications, `network` to network). Within the team it is assigned to the active agent with
the fewest active tickets, with ties going to the lowest id. It is one SQL query, using an outer join to a
grouped subquery, so agents with no tickets count as zero. If no agent covers the team, the ticket stays
`new` and appears in `GET /tickets?assignee=none`.

## Concurrency

Every ticket has a `version` column registered as SQLAlchemy's `version_id_col`, so each `UPDATE` carries
`WHERE version = :old`. The API exposes it as an `ETag`. `PATCH` and `POST /transitions` need `If-Match`:

* no header gives `428 if_match_required`
* a stale version gives `412 version_mismatch`
* a race the check misses is still caught by the versioned UPDATE (`StaleDataError` is mapped to 412)

Comments do not need `If-Match`, because two people can safely reply at once.

## Trade-offs and limitations

* **SQLite** keeps the project self-contained. The models use nothing SQLite-specific, so moving to PostgreSQL
  is a connection-string change, and `SELECT … FOR UPDATE SKIP LOCKED` would then make routing safe across
  several API workers.
* **The `breached` filter** is computed in Python on the SQL-narrowed set, because breach depends on the
  clock and the pause state together. At a larger scale, a stored `breach_at` column kept up to date by a
  scheduled job would let the database index it.
* **Bank holidays** are a hard-coded list for 2026 and 2027. A production system would load them from the
  gov.uk JSON feed once a year.
* **Notifications** (email or Teams when a ticket becomes at risk) are not built. `GET /tickets?breached=true`
  and the `at_risk` status are the hooks a notifier would poll.
