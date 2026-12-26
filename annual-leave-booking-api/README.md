# 🌴 Annual Leave Booking API

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00?logo=sqlalchemy&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)
![pytest](https://img.shields.io/badge/tests-71%20passing-brightgreen)
![coverage](https://img.shields.io/badge/coverage-99%25-brightgreen)

## 🧩 Business problem

Northfold Distribution Ltd (a fictional warehouse and delivery firm with 40 staff) books holiday
on a shared spreadsheet. Part-timers' allowances are worked out by hand and often wrong, two
people in Customer Service were both given the Friday before Christmas off and the phones went
unanswered, and nobody knows how much untaken leave is owed to someone who hands in their
notice. This API replaces the spreadsheet. Staff book leave (including half days), managers
approve or reject it, and the system works out allowances under UK rules: bank holidays counted
inside the allowance, pro-rated for part-timers, starters and leavers, and never below the
**5.6-week statutory minimum**. It also refuses any approval that would leave a team below its
minimum cover, closes the year with capped carry-over, and calculates the holiday pay owed to
leavers.

## 🎯 Skills demonstrated

- **REST API design.** Resource-oriented FastAPI routes, correct status codes (201, 401, 403, 404, 409, 422), and one error shape with stable machine-readable codes.
- **Domain modelling.** UK holiday rules (statutory minimum, pro-rata, bank holiday substitute days, half days, carry-over, leaver accrual) as pure, fully tested functions.
- **Relational data and integrity.** SQLAlchemy 2.0 typed models with CHECK and UNIQUE constraints, indexes, and an audit trail of every decision.
- **Concurrency correctness.** `BEGIN IMMEDIATE` transactions so two managers approving at once cannot both break minimum cover, with a threaded test that proves it. Requests queue for the database on the event loop, so a burst waits its turn instead of using up every worker thread.
- **Security basics.** Role-based access (employee, manager, HR), hashed API keys shown once and replaced if lost, no self-approval, and other people's requests return 404 rather than revealing they exist.
- **Testing.** 71 pytest tests at 99% coverage: unit tests on the rules, service tests, API tests with `TestClient`, race-condition and burst tests, and a reproducible whole-year simulation.

## ✨ Features

- **Allowances**: contractual days + bank holidays (25 + 8 = 33 full-time), pro-rated by days per week, rounded **up** to the half day; bank holidays on a person's working days are deducted automatically.
- **Statutory check**: an employee cannot be created below 5.6 weeks (capped at 28 days).
- **Starters and leavers**: allowance pro-rated by days employed in the leave year.
- **Booking**: whole or half days, working days only (each person's own pattern), England and Wales bank holidays for 2025 to 2028, no overlaps, no crossing 31 December, no booking in the past (except by HR).
- **Approval workflow**: `pending → approved | rejected | cancelled`; only the line manager or HR decides, nobody approves themselves, rejections need a reason.
- **Minimum cover**: approving is refused with `409 below_minimum_cover` and the failing dates if too few people would be left; HR can override with a written reason.
- **Team calendar**: who is off each day, who is scheduled, and which days are below cover.
- **Year-end close**: carries up to 5 unused days into next year and reports what is forfeited; safe to run twice. Leave approved after the close is taken back out of the carry-over, so no day counts twice.
- **Leaver settlement**: accrued minus taken, as days and as pay (or days to recover if leave was taken in advance).
- **Simulation**: a seeded leave year for the whole company, booked through the same rules.

## 🏗 Architecture

```mermaid
flowchart LR
    C[Client] -->|X-API-Key| A[api.py<br/>FastAPI routes]
    A --> S[services.py<br/>business rules]
    S --> E[entitlement.py<br/>allowance maths]
    S --> W[workdays.py<br/>bank holidays and half days]
    S --> M[models.py<br/>SQLAlchemy 2.0]
    M --> D[(SQLite)]
    SIM[simulation.py] --> S
```

The rules live in `services.py`, `entitlement.py` and `workdays.py`; routes only translate HTTP.
Design decisions and trade-offs are in [docs/architecture.md](docs/architecture.md).

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/annual-leave-booking-api
pip install -e .

leave-booking seed          # demo company in leave.db, prints three API keys (HR, manager, employee)
leave-booking serve         # http://127.0.0.1:8000/docs for the interactive OpenAPI page
leave-booking simulate      # a whole simulated leave year, in memory
```

## 📟 Example output

Real responses from the running server after `leave-booking seed` (keys shortened):

```text
$ curl -s localhost:8000/me/balance?year=2027 -H "X-API-Key: lv_Q6fv…"
{"employee_id":17,"year":2027,"full_year_allowance":33.0,"allowance":33.0,"carried_over":0.0,
 "bank_holidays":8,"approved":0.0,"pending":0.0,"available":25.0,"statutory_minimum":28.0}

$ curl -s -X POST localhost:8000/leave-requests -H "X-API-Key: lv_Q6fv…" -H 'content-type: application/json' \
    -d '{"start_date":"2027-03-29","end_date":"2027-04-09","end_half":true,"note":"Easter in Porto"}'
{"id":1,"employee_id":17,"start_date":"2027-03-29","end_date":"2027-04-09","start_half":false,
 "end_half":true,"days":8.5,"status":"pending","note":"Easter in Porto",...}
# Two weeks, minus Easter Monday, minus the last afternoon = 8.5 days.

$ curl -s -X POST localhost:8000/leave-requests/1/approve -H "X-API-Key: lv_S9o7…" \
    -H 'content-type: application/json' -d '{"comment":"Have a good trip"}'
{"id":1,...,"days":8.5,"status":"approved","decision_comment":"Have a good trip","decided_by_id":16,...}

# Two more Customer Service staff approved for 31 March, then a third:
$ curl -s -X POST localhost:8000/leave-requests/4/approve -H "X-API-Key: lv_S9o7…"
HTTP 409
{"error":{"code":"below_minimum_cover",
 "message":"Approving would leave Customer Service below minimum cover on 1 day(s).",
 "details":{"shortfalls":[{"date":"2027-03-31","remaining":5,"min_cover":6}]}}}

$ curl -s "localhost:8000/employees/17/leaver-settlement?leaving_date=2027-05-14" -H "X-API-Key: lv_5Qpg…"
{"employee_id":17,"leaving_date":"2027-05-14","accrued":12.5,"carried_over":0.0,"bank_holidays_taken":4,
 "leave_taken":8.5,"booked_after_leaving":0.0,"balance_days":0.0,"daily_rate":"143.27","amount":"0.00",
 "outcome":"settled"}
```

`leave-booking simulate` (seed 42): every request goes through the same submit, approve, reject,
rebook and cancel functions as the API.

```text
Northfold Distribution Ltd: simulated leave year 2027 (seed 42, 40 staff)

Requests submitted         296
  refused at submission    14 (insufficient_balance 6, overlapping_request 8)
  approved                 262 (8 after rebooking other dates)
  rejected for cover       20 (1 still refused after rebooking)
  cancelled before start   14
Days of leave approved     656.5
Peak month                 July (142.5 days)
Busiest day                2027-12-29 (14 people away)
Days by month              J:9.5 F:10 M:37.5 A:48 M:24.5 J:70.5 J:142.5 A:114.5 S:24.5 O:57 N:45 D:73

Approval rate by team
  Warehouse            93%
  Customer Service     85%
  Transport Planning   98%
  Finance              100%
  People & HR          100%

Year-end close 2027 -> 2028 (carry-over cap 5 days)
  unused days              282.5
  carried over             153.5 (worth £20558.17 in holiday pay)
  forfeited                129 by 20 people

Part-time balance: Jade Owens (WED,THU,FRI)
  allowance 20, bank holidays on working days 2, approved 6, available 12

Leaver settlement on 2027-06-30
  accrued 17, bank holidays 5, taken 7 -> 5 days, £572.12 (pay_in_lieu)
```

## 📊 Key insights / results

From the seeded simulation of 2027 (40 staff, 296 requests):

1. **The cover rule bites where cover is tight.** Customer Service (minimum 6 of 9, many part-timers) had 85% of requests approved first time, against 98 to 100% in the back-office teams. Of the 20 refusals, 8 were followed by a successful rebooking a week or two away.
2. **July and August are 39% of all leave** (257 of 656.5 days). Managers should open summer booking early and publish the cover rules before the rush.
3. **Untaken leave is a real liability.** 282.5 days were unused at year end. The 5-day cap carried 153.5 days into 2028 (about £20,600 of holiday pay) and 20 people forfeited 129 days, which is a wellbeing flag and a reason for a mid-year nudge.
4. **Part-time allowances are now right without hand calculations.** A Wednesday-to-Friday worker gets 20 days, and only the 2 bank holidays that land on their days are taken off.
5. **Leaver pay is automatic.** The June leaver is owed 5 days (£572.12), worked out to the penny from their accrual, bank holidays and leave taken.

## 🧭 Usage

| Method and path | Who | What it does |
|---|---|---|
| `GET /health` | anyone | Liveness and version |
| `GET /bank-holidays/{year}` | anyone | England and Wales bank holidays |
| `GET /me` · `GET /me/balance?year=` | any user | Your profile and balance |
| `GET /employees/{id}/balance` | self, manager, HR | Someone's balance |
| `POST /leave-requests` | any user (HR for others) | Book leave, whole or half days |
| `GET /leave-requests?status=&employee_id=` | any user | Your requests, your reports' requests, or all (HR) |
| `GET /leave-requests/{id}` · `/cover-check` | self, manager, HR | A request, and whether approving it breaks cover |
| `POST /leave-requests/{id}/approve` | manager, HR | Approve (HR may set `override_cover` with a comment) |
| `POST /leave-requests/{id}/reject` | manager, HR | Reject with a reason |
| `POST /leave-requests/{id}/cancel` | self (before it starts), HR | Cancel |
| `GET /teams/{id}/calendar?from=&to=` | team members, managers, HR | Who is off each day and cover status |
| `POST /teams` · `POST /employees` | HR | Set up teams and staff (returns the new API key once) |
| `POST /employees/{id}/api-key` | HR | Replace a lost API key (the old one stops working) |
| `POST /leave-years/{year}/close` | HR | Carry unused days into next year (cap 5) |
| `GET /employees/{id}/leaver-settlement?leaving_date=` | manager, HR | Holiday owed or to recover on leaving |

| CLI | What it does |
|---|---|
| `leave-booking seed [--db URL] [--year 2027]` | Create the demo company and print three API keys |
| `leave-booking serve [--db URL] [--host] [--port]` | Run the API with uvicorn |
| `leave-booking simulate [--year 2027] [--seed 42] [--json]` | Simulate a leave year and print the report |

## 📁 Project structure

```text
annual-leave-booking-api/
├── src/leave_booking/
│   ├── __init__.py        # package docstring and version
│   ├── __main__.py        # CLI: seed, serve, simulate
│   ├── api.py             # FastAPI app, auth dependencies, routes, error handler
│   ├── database.py        # engine with BEGIN IMMEDIATE and foreign keys
│   ├── entitlement.py     # statutory minimum, pro-rata, carry-over, daily rate
│   ├── errors.py          # DomainError -> 404 / 403 / 409 / 422
│   ├── models.py          # SQLAlchemy 2.0 models and constraints
│   ├── schemas.py         # Pydantic v2 request and response models
│   ├── services.py        # business rules
│   ├── simulation.py      # seeded company and leave year
│   └── workdays.py        # bank holidays, working patterns, half days
├── tests/                 # 71 tests: rules, services, API, concurrency, simulation
├── docs/architecture.md   # layers, lifecycle, decisions and trade-offs
├── pyproject.toml
├── LICENSE
└── README.md
```

## 🛠 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                      # 71 tests with a coverage report
```

All data is synthetic and the company and people are fictional. Holiday rules follow common UK
practice for illustration and are not legal advice.

## 📄 License

MIT. See [LICENSE](LICENSE).
