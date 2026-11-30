# ⏱ Tiered API Rate Limiter

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![pytest](https://img.shields.io/badge/tests-78%20passing-brightgreen)
![coverage](https://img.shields.io/badge/coverage-99%25-brightgreen)

## 🧩 Business problem

Northline Rail (a fictional train operator) publishes a free open data API with station
lists, live departure boards and journey searches. Thousands of developers use it, from
students' timetable bots to commercial journey-planner apps and the station screens
themselves. Last winter one partner's scraper sent 40,000 journey searches in ten minutes
and slowed the API for everyone. The operator needs **fair-usage limits per plan**: free
keys get short bursts and a modest steady rate, paying developers more, and contracted
partners only burst control. Some calls also cost far more to serve than others, so a
journey search should count five times as much as a station lookup. This project is the
rate-limiting layer that enforces those rules in front of the API, returns standard
headers so client libraries can back off on their own, and still holds when several
worker processes share the limits.

## 🎯 Skills demonstrated

- **Algorithm design and trade-offs.** Five rate-limiting algorithms (fixed window, sliding log, sliding counter, token bucket, GCRA) written as pure functions, then measured against each other on the same traffic.
- **Concurrency and correctness.** An atomic read-decide-write cycle (a lock in memory, `BEGIN IMMEDIATE` in SQLite), checked by firing 400 simultaneous requests from 8 threads at a limit of 100.
- **REST API design.** FastAPI dependency injection, `429` with `Retry-After`, IETF `RateLimit-Policy` / `RateLimit` headers, and one consistent JSON error format.
- **Configuration as code.** A validated TOML file of plans, per-operation costs and SHA-256-hashed API keys. Bad config is rejected at start-up.
- **Observability.** A Prometheus `/metrics` endpoint counting allowed and denied requests per client, and which rule did the blocking.
- **Testing.** 78 pytest tests at 99% coverage: exact timing through an injectable clock, an equivalence test between GCRA and token bucket, contention tests and HTTP tests through `TestClient`.

## ✨ Features

| Area | What it does |
|---|---|
| Algorithms | `fixed_window`, `sliding_window_log`, `sliding_window_counter`, `token_bucket`, `gcra`, chosen per rule in config |
| Plans | Each plan is a list of rules (e.g. burst/second + minute + day); a request must pass **all** of them |
| All-or-nothing | A denied request consumes nothing from any rule, so retrying a blocked endpoint never drains other allowance |
| Weighted cost | `stations`=1, `departures`=2, `journeys`=5, `usage`=0 units |
| Shared state | `MemoryStore` for one process; `SQLiteStore` (WAL, `BEGIN IMMEDIATE`) shared by every worker on a host |
| Headers | `RateLimit-Policy`, `RateLimit`, `X-RateLimit-Limit/Remaining/Reset`, and `Retry-After` on 429 |
| Self-service | `GET /v1/usage` shows each rule's remaining allowance without spending any |
| Ops | `GET /metrics` (Prometheus text format), `GET /health`, Swagger UI at `/docs` |
| Tooling | CLI to serve, compare algorithms, run the contention test, list plans and hash new API keys |

## 🏛 Architecture

```mermaid
flowchart LR
    C[API client] -->|X-API-Key| D["FastAPI dependency<br/>charge_&lt;operation&gt;"]
    D -->|SHA-256 lookup| K[(plans.toml<br/>plans · costs · key hashes)]
    D --> L[RateLimiter<br/>all-or-nothing over rules]
    L --> A["algorithms.py<br/>pure (state, now, cost) → decision"]
    L --> S[(Store<br/>Memory or SQLite)]
    D -->|allowed + headers| R[Rail endpoints]
    D -->|denied| E["429 + Retry-After<br/>{error: rate_limited}"]
    D --> M[/metrics/]
```

Design decisions, the algorithm comparison and the concurrency model are in
[docs/architecture.md](docs/architecture.md).

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/tiered-api-rate-limiter
pip install -e .
api-rate-limiter serve            # http://127.0.0.1:8000/docs
```

Demo keys: `demo-free-key`, `demo-pro-key`, `demo-partner-key`.

```bash
curl -i -H "X-API-Key: demo-free-key" "http://127.0.0.1:8000/v1/journeys?origin=LDS&destination=YRK"
```

To share limits between several worker processes, point them at one SQLite file:
`api-rate-limiter serve --db limits.db`.

## 🖥 Example output

Captured from a real run. A journey search on a free key costs 5 of the 10 burst tokens:

```text
HTTP/1.1 200 OK
ratelimit-policy: "burst";q=10;w=1, "minute";q=60;w=60, "day";q=2000;w=86400
ratelimit: "burst";r=5;t=1
x-ratelimit-limit: 10
x-ratelimit-remaining: 5
x-ratelimit-reset: 1
{"origin":"LDS","destination":"YRK","journeys":[{"depart":"09:16","arrive":"10:21","duration_minutes":65,"changes":0,"fare_gbp":22.15}, ...]}
```

The third search in the same second is refused, with the exact wait in the body:

```text
HTTP/1.1 429 Too Many Requests
ratelimit: "burst";r=0;t=1
retry-after: 1
{"error":{"code":"rate_limited","message":"The 'burst' limit of your free plan is used up; retry later.","rule":"burst","retry_after_seconds":0.482}}
```

`GET /metrics` after those three calls:

```text
ratelimit_requests_total{client="student-timetable-bot",plan="free",outcome="allowed"} 2
ratelimit_requests_total{client="student-timetable-bot",plan="free",outcome="denied"} 1
ratelimit_denials_total{plan="free",rule="burst"} 1
```

`api-rate-limiter compare` replays seeded traffic against every algorithm at **100 requests
per 60 s**. *peak/60s* is the most requests admitted in any rolling minute; an ideal limiter
never goes above 100.

```text
Boundary burst: 100 requests either side of a minute boundary  [limit 100 per 60 s, 200 requests]
algorithm                allowed  denied  peak/60s  over limit  peak/1s  state bytes
------------------------------------------------------------------------------------
fixed_window                 200       0       200        +100      100           26
sliding_window_log           100     100       100           0      100          599
sliding_window_counter       101      99       101          +1      100           41
token_bucket                 103      97       103          +3      100           48
gcra                         103      97       103          +3      100           26

Shared key: steady app + scraper bursting 80 requests every 90 s (10 min)  [limit 100 per 60 s, 1015 requests]
algorithm                allowed  denied  peak/60s  over limit  peak/1s  state bytes
------------------------------------------------------------------------------------
fixed_window                 807     208       125         +25       50           27
sliding_window_log           790     225       100           0       49         1747
sliding_window_counter       719     296       106          +6       49           42
token_bucket                1015       0       140         +40       52           57
gcra                        1015       0       140         +40       52           25
```

```text
$ api-rate-limiter contention
SQLite store, 8 threads x 50 requests = 400 at the same instant, limit 100: admitted 100 -> OK
```

## 💡 Key results

- **A fixed window let through double the limit.** 200 requests in two seconds either side of a minute boundary all got through on a fixed window. The sliding counter held that to 101, using 41 bytes of state per client.
- **The sliding log is exact, but its state grows with traffic.** It never went above 100 in any minute, but it needed 1,747 bytes per client against 25 for GCRA. That is about 70 times as much, and it grows with the limit, so it only suits small limits.
- **Token bucket and GCRA control the rate, not the count in a window.** Both admitted all 1,015 scraper-mixed requests, with up to 140 in one minute, because a client can spend a full bucket and then the refill on top. That is why every plan pairs a burst bucket with a sliding-minute rule.
- **GCRA and token bucket made identical decisions on 600 random weighted requests** (tested). GCRA stores one timestamp instead of a token count plus a timestamp.
- **No over-admission under contention.** With `BEGIN IMMEDIATE`, 400 simultaneous requests from 8 threads against a limit of 100 admitted exactly 100. A second test does the same through two app instances sharing one SQLite file.

## 🧰 Usage

| Command | What it does |
|---|---|
| `api-rate-limiter serve [--db FILE] [--config FILE] [--port N]` | Run the rail API behind the limiter (in-memory or shared SQLite state) |
| `api-rate-limiter compare [--scenario boundary\|scraper\|all] [--limit N] [--window S] [--seed N]` | Compare the five algorithms on seeded synthetic traffic |
| `api-rate-limiter contention [--threads N] [--requests N] [--limit N]` | Hammer the SQLite store from many threads and check nothing is over-admitted |
| `api-rate-limiter plans [--config FILE]` | Print the configured plans, rules and operation costs |
| `api-rate-limiter hash-key KEY` | Print the SHA-256 hash to add a new API key to `plans.toml` |

| Endpoint | Cost | Notes |
|---|---|---|
| `GET /v1/stations` | 1 | Station list |
| `GET /v1/departures/{crs}` | 2 | Next 8 departures, e.g. `/v1/departures/LDS` |
| `GET /v1/journeys?origin=&destination=` | 5 | Three journey options with fares |
| `GET /v1/usage` | 0 | Remaining allowance per rule |
| `GET /metrics`, `GET /health` | – | No key needed |

## 📁 Project structure

```text
tiered-api-rate-limiter/
├── src/api_rate_limiter/
│   ├── __init__.py          # package docstring and version
│   ├── __main__.py          # CLI: serve, compare, contention, plans, hash-key
│   ├── algorithms.py        # five algorithms as pure functions
│   ├── storage.py           # MemoryStore and SQLiteStore transactions
│   ├── limiter.py           # all-or-nothing multi-rule checks, binding rule
│   ├── config.py            # TOML loading and validation, hashed API keys
│   ├── plans.toml           # default plans, operation costs, demo keys
│   ├── api.py               # FastAPI app, headers, errors, Prometheus metrics
│   ├── rail_data.py         # deterministic demo timetable data
│   └── simulation.py        # traffic generators, comparison, contention test
├── tests/                   # 78 pytest tests (algorithms, limiter, stores, config, API, CLI)
├── docs/architecture.md     # design decisions, trade-offs, limitations
├── pyproject.toml
├── LICENSE
└── README.md
```

## 🛠 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                       # 78 tests, 99% coverage
```

All randomness is seeded and the API takes an injectable clock, so every test is
deterministic and needs no network.

## 📄 License

MIT. See [LICENSE](LICENSE).
