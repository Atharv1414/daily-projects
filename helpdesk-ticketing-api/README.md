# 🎫 Helpdesk Ticketing API

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063)
![JWT](https://img.shields.io/badge/auth-JWT-black)

## Business problem

A logistics company's IT service desk has eight agents in four teams and gets about 20 tickets a day, mostly
password and access problems, laptop faults and warehouse-system issues. Tickets arrive by email into a
shared inbox, nobody knows which ones are about to miss their SLA, and the SLA spreadsheet counts weekends,
evenings and the days a ticket spent waiting on the customer, so the monthly compliance figure is wrong.
This REST API replaces the inbox. Each ticket gets an ITIL priority from impact and urgency, goes to the
least-loaded agent in the right team, and carries response and resolution clocks that only run in business
hours, skip UK bank holidays, and stop while the desk waits on the customer. Managers get a live SLA report
and a workload view that shows where the queue is building up.

## 🎯 Skills demonstrated

- **REST API design.** Resource routes and a separate `/transitions` sub-resource for workflow actions, correct status codes (201, 401, 403, 404, 409, 412, 422, 428), filtering, sorting and pagination, and one error envelope with machine-readable codes.
- **Domain modelling.** An explicit ticket state machine with per-role rules, the ITIL impact x urgency priority matrix, and SLA targets on two calendars (24x7 for P1, business hours for the rest).
- **Date and time correctness.** A working-time calendar that handles opening hours, weekends, England and Wales bank holidays with substitute days, and the British Summer Time change, tested with a 300-case round-trip property check.
- **Concurrency control.** Optimistic locking with SQLAlchemy `version_id_col`, exposed as `ETag` and `If-Match`, with 428 when the header is missing and 412 when it is stale.
- **Security.** Salted PBKDF2-SHA256 password hashing, JWT bearer tokens with expiry checked against an injectable clock and a signing secret the server will not start without, role-based access, and requesters getting 404 (not 403) for other people's tickets and never seeing internal notes.
- **Testing and reporting.** 49 pytest tests at 99% coverage through FastAPI's `TestClient`, plus a seeded discrete-event simulation that drives the real service layer to produce a reproducible SLA report.

## Features

| Area | What it does |
|---|---|
| Accounts | Self-service requester sign-up, login (JWT), `GET /me`; admins create agents in a team |
| Raising tickets | Priority from impact x urgency; response and resolution due dates set on the right calendar |
| Routing | The category picks the team, then the least-loaded active agent gets it; unrouted tickets stay `new` |
| Workflow | `new → open ⇄ pending_customer → resolved → closed`, reopen within 5 business days, note required to resolve |
| SLA clocks | First public agent reply stops the response clock; waiting on the customer pauses resolution; live `on_track` / `at_risk` / `breached` / `paused` / `met` status and minutes remaining |
| Conversation | Public replies and internal notes; a customer reply to a waiting ticket restarts its clock |
| Worklist | `GET /tickets` with status, priority, team, assignee (`me`, `none` or an id), breached and text filters; soonest due first |
| Concurrency | `ETag` on every ticket response; `If-Match` required on `PATCH` and transitions |
| Audit | Append-only event log per ticket: created, assigned, first response, priority and status changes |
| Reporting | `GET /reports/sla` (compliance by priority, optional date window), `GET /reports/workload` (queue per team) |
| Housekeeping | `POST /admin/auto-close` closes tickets left resolved beyond the reopen window |
| Docs | Interactive OpenAPI at `/docs` |

## Architecture

```mermaid
flowchart LR
    C[Portal / agent console] -->|JSON + Bearer JWT + If-Match| R[FastAPI routers]
    R --> D[deps: session, clock,<br/>current_user, If-Match]
    R --> S[services.py<br/>workflow, routing, comments]
    S --> W[workflow.py<br/>state machine]
    S --> L[sla.py<br/>priority matrix, targets]
    L --> K[business_hours.py<br/>business + 24x7 calendars]
    S --> M[SQLAlchemy models<br/>version_id_col]
    M --> DB[(SQLite)]
    RP[reports.py] --> L
    RP --> M
```

The state diagram, the SLA pause maths, the routing query and the trade-offs are in
[docs/architecture.md](docs/architecture.md).

## Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/helpdesk-ticketing-api && pip install -e .

helpdesk-api walkthrough   # one ticket through the real HTTP API, in memory
helpdesk-api demo          # simulate a month on the desk and print the SLA report
helpdesk-api serve         # http://127.0.0.1:8000/docs (needs HELPDESK_JWT_SECRET, see below)
```

```bash
# with the server running
curl -s -X POST localhost:8000/auth/register -H 'content-type: application/json' \
  -d '{"email":"amelia@harbourside.co.uk","name":"Amelia","password":"requester-pass-1"}'
TOKEN=$(curl -s -X POST localhost:8000/auth/token -H 'content-type: application/json' \
  -d '{"email":"amelia@harbourside.co.uk","password":"requester-pass-1"}' | python -c 'import json,sys;print(json.load(sys.stdin)["access_token"])')
curl -s -X POST localhost:8000/tickets -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"subject":"Locked out after password expiry","description":"Since 8am","category":"access","impact":"medium","urgency":"high"}'
```

## Example output

`helpdesk-api walkthrough` raises a ticket 45 minutes before closing on the Friday before Christmas and
follows it through the API. The due dates skip the weekend, the pause, and both Christmas bank holidays:

```text
POST  /auth/register               -> 201  requester #2
POST  /tickets                     -> 201  HD-000001 P3 -> Owen Price (identity)
      raised Fri 18 Dec 16:45; respond by Mon 21 Dec 12:15, resolve by Wed 23 Dec 16:45
POST  /tickets/1/comments          -> 201  first public reply, Monday 09:40
      response SLA: met
POST  /tickets/1/transitions       -> 200  -> pending_customer, clock paused
PATCH /tickets/1                   -> 412  stale If-Match "3": version_mismatch
POST  /tickets/1/comments          -> 201  customer replies Tuesday 11:10
      back to open; resolve-by moved to Tue 29 Dec 09:45 (clock stopped for 600 business minutes)
GET   /tickets?breached=true       -> 200  0 breached
POST  /tickets/1/transitions       -> 200  -> resolved, resolution SLA met
POST  /tickets/1/comments          -> 403  requester writes an internal note: forbidden
GET   /tickets/1/events            -> 200  created > assigned > first_response > pending_customer > open > resolved
```

`helpdesk-api demo` runs a seeded discrete-event simulation of a fictional company (40 staff, 8 agents,
420 tickets over four weeks, 10% raised out of hours, customers who take a day to reply, a few reopens).
It calls the same service functions as the API, in time order, and prints the same figures that
`GET /reports/sla` and `GET /reports/workload` return:

```text
Harbourside Logistics service desk: 420 tickets raised 30 Nov - 24 Dec 2026
Report as at Tue 29 Dec 2026 12:00 (Europe/London)

SLA compliance by priority
Pri  Target                 Tickets  Resp met  Resol met  Median h Open late Reopened
P1   0.25h / 4h 24x7              6     83.3%      66.7%       2.3         0        0
P2   1h / 8h business            26     73.1%      54.2%       6.5         0        4
P3   4h / 25.5h business         83     92.8%      84.8%      11.4         2        8
P4   8.5h / 42.5h business      305     93.4%      90.2%      18.4         9       19
All                             420     91.9%      86.4%      16.2        11       31

Breaches by category (response or resolution)
  access     57 of 158 (36%)
  hardware    7 of 105 (7%)
  software    9 of 98  (9%)
  network     3 of 59  (5%)

Open workload by team
Team          Agents  Open  Waiting  Late  At risk  Per agent
applications       2     6        4     0        0          5
desktop            3     4        4     0        0        2.7
identity           1    21        5    11        8         26
network            2     4        1     0        0        2.5

Auto-closed after the 5-business-day reopen window: 265
```

"Median h" is working hours to resolve on the priority's calendar, minus time waiting on the customer.

## Key insights / results

From the simulated month above (seed 7). The data is synthetic, but the report is the one a desk manager
would get from the API.

1. **One understaffed team causes most of the misses.** Access tickets are 38% of the volume (158 of 420) but
   75% of all SLA breaches (57 of 76). The identity team has one agent carrying 26 active tickets, against
   2.5 to 5 per agent elsewhere. A second identity agent, or self-service password reset, is the fix.
2. **Urgent work does worst.** P2 tickets met their 8-hour resolution target only 54.2% of the time, against
   90.2% for P4, because a short target has no slack when the assigned agent is already loaded. Overall
   resolution compliance is 86.4%.
3. **Pausing the clock matters.** In the walkthrough, 600 business minutes waiting on the customer, plus the
   two Christmas bank holidays, moved the resolution deadline from Wednesday 23 December to Tuesday 29
   December. A spreadsheet that ignores pauses penalises agents for time the customer took.
4. **Calendars change the answer.** A P3 raised at 16:45 on Friday 18 December is not due until 16:45 on
   Wednesday 23 December. Counted in elapsed hours, its 25.5-hour target would have run out at 18:15 on the
   Saturday, before anyone was at work.

## Usage

| Command / endpoint | What it does |
|---|---|
| `helpdesk-api serve [--host --port]` | Run the API with uvicorn (database `helpdesk.db` by default) |
| `helpdesk-api walkthrough` | Scripted HTTP tour of one ticket, in memory |
| `helpdesk-api demo [--seed N --tickets N]` | Seeded month-long simulation and SLA report |
| `POST /auth/register` · `POST /auth/token` · `GET /me` | Accounts and JWT login |
| `POST /tickets` · `GET /tickets` · `GET /tickets/{id}` | Raise, browse (filters, paging) and read tickets |
| `PATCH /tickets/{id}` | Agent: change priority or assignee (`If-Match` required) |
| `POST /tickets/{id}/transitions` | Move through the workflow: `{"to": "resolved", "note": "…"}` (`If-Match` required) |
| `POST /tickets/{id}/comments` · `GET …/comments` | Public replies and internal notes |
| `GET /tickets/{id}/events` | Audit trail (staff) |
| `GET /reports/sla?start=&end=` · `GET /reports/workload` | Manager reports (staff) |
| `POST /admin/agents` · `POST /admin/auto-close` | Administration |

Configuration: `HELPDESK_DATABASE_URL`, `HELPDESK_JWT_SECRET`, `HELPDESK_TOKEN_TTL_MINUTES`.
`serve` refuses to start unless `HELPDESK_JWT_SECRET` is set to at least 32 characters, so the server can
never run on a signing key that is published in the source:

```bash
export HELPDESK_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
```

## Project structure

```text
helpdesk-ticketing-api/
├── src/helpdesk_api/
│   ├── __init__.py          # package docstring and version
│   ├── __main__.py          # CLI: serve | demo | walkthrough
│   ├── main.py              # app factory, error handlers
│   ├── api/
│   │   ├── deps.py          # session, clock, current user, If-Match parsing
│   │   ├── auth.py          # register, token, me
│   │   ├── tickets.py       # tickets, transitions, comments, events
│   │   └── admin.py         # reports, agents, auto-close
│   ├── services.py          # business rules: routing, workflow, comments, pauses
│   ├── workflow.py          # state machine
│   ├── sla.py               # priority matrix, targets, SLA status
│   ├── business_hours.py    # business-hours and 24x7 calendars, UK bank holidays
│   ├── reports.py           # SLA compliance and workload
│   ├── models.py            # SQLAlchemy models with optimistic locking
│   ├── schemas.py           # Pydantic request/response models
│   ├── security.py          # PBKDF2 hashing, JWT
│   ├── database.py · config.py · clock.py · errors.py
│   ├── simulation.py        # seeded discrete-event simulation for the demo
│   └── walkthrough.py       # scripted HTTP tour
├── tests/                   # 49 tests: calendars, SLA, auth, tickets, reports, CLI
├── docs/architecture.md     # lifecycle, SLA maths, routing, concurrency, trade-offs
├── pyproject.toml
├── LICENSE
└── README.md
```

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest            # 49 tests, coverage report included
```

All time-dependent code takes `now` from an injectable clock, so tests set the time to a Friday afternoon,
Christmas Eve or the BST change instead of waiting for it.

## License

MIT. See [LICENSE](LICENSE).
