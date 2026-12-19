# 📡 Brindlecombe Fibre: Street-by-Street Pledge Register

A full-stack site for Brindlecombe Fibre, an invented community broadband co-op that lays full fibre one street cabinet at a time. Residents find their address by postcode, see how close their area is to being built, and pledge to take a service. The moment an area crosses both of its lines (35% of premises pledged, and pledges covering half the build cost) the API books the first month with a free civils crew, exactly once, and tells the person whose pledge tipped it. The front end is React with hand-written SCSS and an SVG town map where a fibre strand from the headend lights up as each area fills; the back end is FastAPI on MySQL.

![Home page: the town map with fibre strands lit by pledges](docs/home-desktop.png)

| Pledging, with a live preview of what the pledge does | An area page in dark mode | On a phone |
|---|---|---|
| ![Pledge form](docs/pledge-desktop.png) | ![Station Hill area page, dark](docs/area-dark.png) | ![Home on a phone](docs/home-phone.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    W[React site<br/>postcode search, pledge form,<br/>SVG map, area pages] -- /api --> A[FastAPI]
    A --> P[Pledge service<br/>one transaction:<br/>insert, bump totals,<br/>check thresholds, book month]
    A --> S[Read models<br/>window functions:<br/>RANK, running SUM]
    P --> D[(MySQL 8.4)]
    S --> D
    C[[contract.json<br/>rules, worked examples,<br/>recorded responses]] -. tests on both sides .- W
    C -. generated from .- A
```

Design decisions, the alternatives I rejected and the known limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer (full stack) · **Stack:** React 19, JavaScript, Vite, SCSS with light and dark tokens, React Bits CountUp, Vitest + Testing Library, Playwright + axe · Python, FastAPI, SQLAlchemy Core, MySQL 8.4 (PyMySQL) and SQLite, Hypothesis, pytest

## 🧩 The problem

Community fibre networks only dig where enough people will sign up, because each street cabinet costs tens of thousands of pounds. They need a register that answers, for every household and for the board:

- *Is my address in the plan, and how close is my area?*
- *What does my pledge change?*
- *When an area has enough, which month do the crews go, and can we be sure we never double-book a crew or confirm an area twice when two neighbours pledge at the same moment?*

Rural areas make it harder: a farmhouse costs about six times as much to reach as a terrace, so vouchers count towards the money but those areas still need more of their neighbours.

## ✨ Features

**Site (`web/`)**
- **Town map in SVG:** eight cabinet areas, coloured by status, each joined to the headend by a fibre strand that lights up in proportion to its pledges. Every area is a keyboard-reachable link with a full text label.
- **Address check:** postcode search (validated with the same rule as the API, and kept in the address bar so a result can be shared), street-name search, and a list of every address at the postcode with pledged ones marked.
- **Pledge form with a live preview:** choose a plan and the form shows what your pledge does to the area ("Your pledge would tip Station Hill over both lines"), using the same business-case maths as the API. Errors are listed in a focused summary and against each field.
- **Area pages:** both thresholds as meters with the line marked, and a "ribbon" per street where each block is one address.
- **Build plan:** booked months with crew capacity, and a weekly running-total chart per area (the chosen area is kept in the address).
- **Withdraw a pledge** with its reference and withdraw code; FAQ; 404 page.
- Works from 360 px, keyboard operable, visible focus, light and dark, reduced motion respected (CountUp stops), axe-clean on every page.

**API (`api/`)**
- **Exactly-once build trigger:** row lock on the area, `UPDATE ... WHERE status = 'gathering'`, and a unique event row; proved by a MySQL test where six concurrent pledges cross the line together and exactly one confirms it.
- **Crew capacity that cannot overbook:** `UPDATE build_months SET booked = booked + 1 WHERE booked < capacity`, backed by a CHECK constraint.
- **One pledge per address** with `UNIQUE(active_premise_id)` (NULL once withdrawn, so history is kept).
- **Idempotency keys** with request fingerprints: a retry replays the stored response, a reused key with a different body is refused.
- Withdraw codes stored only as HMAC; staff API behind signed tokens with PIN lockout; per-client rate limit on pledging; masked emails and pagination in the staff list.
- Read models with window functions (`RANK() OVER`, running `SUM() OVER`) that run on MySQL and SQLite; a reconciliation endpoint that re-aggregates pledges against the running counters.
- Ordered migrations with a `schema_migrations` table, structured JSON logs with request ids, Dockerfile.
- **Seeded town:** 1,875 premises on 46 streets across eight areas, 643 active pledges since September plus withdrawn ones, one area live, one confirmed, and Station Hill exactly one pledge short.

## 🚀 Quick start

```bash
make install          # pip install -e ".[dev]" in api/, npm ci in web/
make api              # FastAPI on http://127.0.0.1:8000 (SQLite, seeded on first run)
make web              # Vite on http://localhost:5173, proxying /api
```

Try postcode **BC2 5SL** (Station Hill, one pledge from its build) or any postcode shown on an area page. Point the API at MySQL with `DATABASE_URL=mysql+pymysql://user@host/db`. The staff demo PIN is in `api/src/brindlecombe_fibre/config.py` (override with `STAFF_PIN`).

## 📟 Example output

The demo pledge recorded in the contract, from the real API on the seeded town. Station Hill had 98 of 282 premises (34.75%) and its funding was already met; pledge number 99 takes it to 35.11%:

```json
{
  "reference": "BF-27CSPJ",
  "withdraw_code": "9G6GTM",
  "plan": "town-500",
  "monthly_pence": 3300,
  "triggered_build": {
    "area": "BC-03",
    "build_month": "2027-01",
    "detail": "Station Hill met both thresholds; build booked for 2027-01"
  },
  "area": { "code": "BC-03", "status": "confirmed", "pledged": 99, "premises": 282,
            "take_up": 0.3511, "funding": 0.5814, "build_cost_pence": 8460000 }
}
```

The seeded town on 19 December 2026 (`GET /api/town`):

| Area | Status | Pledged | Take-up | Cost covered | Still needed |
|---|---|---:|---:|---:|---|
| Market Square | live | 153 / 263 | 58.2% | 105% | – |
| Tannery Row | confirmed | 107 / 261 | 41.0% | 64% | – |
| Station Hill | gathering | 98 / 282 | 34.8% | 58% | 1 pledge |
| Upper Brindle (rural) | gathering | 56 / 139 | 40.3% | 46% | £9,704 of funding |
| Kingsmead | gathering | 88 / 325 | 27.1% | 51% | 26 pledges |
| Wharf & Canal | gathering | 51 / 213 | 23.9% | 35% | 24 pledges and £13,655 |
| Coldharbour (rural) | gathering | 18 / 63 | 28.6% | 25% | 5 pledges and £38,104 |
| Millbrook | gathering | 72 / 329 | 21.9% | 31% | 44 pledges and £21,615 |

Upper Brindle shows the rural problem: 40% of the village has pledged, more than any town area still gathering, but at £1,950 a premise it is still about £9,700 short.

### ⏱ Latency

`make bench` (in-process TestClient, seeded town, 60 calls each; MySQL 8.4 run with `./scripts/with-mysql.sh`):

| Endpoint | SQLite p50 | MySQL p50 | MySQL p95 |
|---|---:|---:|---:|
| `GET /api/town` | 1.61 ms | 2.02 ms | 2.30 ms |
| `GET /api/areas/BC-04` (street ranks) | 1.75 ms | 2.65 ms | 2.99 ms |
| `GET /api/premises` (postcode) | 1.84 ms | 2.37 ms | 2.58 ms |
| `GET /api/timeline` (running totals) | 2.72 ms | 4.22 ms | 4.75 ms |
| `POST /api/pledges` (full transaction) | 2.07 ms | 3.15 ms | 3.77 ms |

## 🏗 Project structure

```text
brindlecombe-fibre/
├── api/
│   ├── src/brindlecombe_fibre/
│   │   ├── domain.py      # plans, vouchers, the two thresholds (pure)
│   │   ├── db.py          # tables, constraints, ordered migrations
│   │   ├── pledges.py     # pledge / withdraw transactions, build trigger, idempotency
│   │   ├── stats.py       # postcode lookup, area pages, league, timeline, reconcile
│   │   ├── security.py    # withdraw codes, staff tokens, sliding-window limits
│   │   ├── seed.py        # the invented town and its pledge history
│   │   ├── app.py         # FastAPI routes, JSON logs, error mapping
│   │   ├── contract.py    # records ../contract/contract.json from the real API
│   │   └── cli.py         # serve | seed | contract | bench
│   ├── tests/             # 50 pytest tests (3 MySQL-only)
│   ├── scripts/with-mysql.sh
│   └── Dockerfile
├── web/
│   ├── src/pages/         # Home, Check, Area, Build, HowItWorks, NotFound
│   ├── src/components/    # TownMap, Meter, StreetRibbons, TimelineChart, PostcodeForm, bits/CountUp
│   ├── src/lib/           # api, businessCase, format, router
│   ├── src/styles/        # tokens, base, layout, components, pages
│   ├── tests/             # 34 Vitest tests
│   └── e2e/               # Playwright + axe, desktop and phone
├── contract/contract.json
└── docs/                  # ARCHITECTURE.md, screenshots
```

## 🎯 Skills demonstrated

- **Product-led front end:** a site designed around one idea (the strand that lights up), real copy, a form that explains its own consequence before you submit it, and states for loading, empty, error and success.
- **Accessibility as a test, not a hope:** axe on every page in light and dark, keyboard journeys, focus management on route change and on the error summary, `role="meter"` with text values, 360 px layouts.
- **Concurrency-safe back end:** unique indexes, conditional updates and row locks instead of read-then-write, with races proved against a real MySQL server.
- **API design:** idempotency keys, stable error codes with human messages, pagination, masked personal data, rate limiting, signed tokens.
- **Keeping two codebases honest:** a contract generated from the real API that both test suites replay, plus shared worked examples for the one rule implemented twice.
- **SQL:** window functions written once for two engines, migrations, CHECK constraints, a reconciliation query, and `EXPLAIN` checked in a test.

## 🧪 Running tests

```bash
cd api && pytest -q                            # 47 pass, 3 MySQL tests skipped
cd api && ./scripts/with-mysql.sh pytest -q    # all 50 against a throwaway MySQL 8.4
cd web && npm run lint && npm test             # 34 Vitest tests
cd web && PW_CHANNEL=chrome npm run e2e        # 10 Playwright runs (desktop + phone)
```

CI runs the API tests again with real MySQL and MongoDB servers (this project uses MySQL), because of the `api/.ci-databases` file.

**Credits:** CountUp from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The hub-and-spoke hero map is inspired by a 21st.dev community hero component (a central node with lines out to satellite nodes); it was written from scratch here as an SVG map in the project's own SCSS.

## 📄 License

MIT. Brindlecombe, its streets, residents and co-op are invented; any resemblance to a real network is accidental.
