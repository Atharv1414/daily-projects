# 🚲 Steepside Cargo Co-op: Hill-Aware Courier Booking

A full-stack website for Steepside, an invented rider-owned cargo-bike courier in Kelderby, an invented hilly northern English city. Senders get a live price on a hand-drawn contour map, choose a two-hour collection slot and track their parcel. Riders sign in to a job board and take jobs. A public page shows what the co-op adds up to. The memorable idea is that **routes and prices follow the hills**. The router treats every metre of climb as twelve metres on the flat, so it rides round Kirk Brow when a van's satnav would go over it, and the price itemises the climbing. The React front end and the FastAPI + MySQL back end share one JSON contract, so the price on screen is the price in the database.

![Home page: a contour map of Kelderby with a yellow route drawn from Station Square to Ashby Heights](docs/home.png)

| Send a parcel | Tracking, dark mode |
|---|---|
| ![Booking page with the map, the avoided Kirk Brow shortcut dashed, and the route summary](docs/send.png) | ![Tracking page showing progress and the route on a dark map](docs/track-dark.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph web [web/ · React 19 + Vite]
      M[CityMap SVG<br/>marching-squares contours] --> Q[Live quote<br/>pricing.js + kelderby.js]
      Q --> B[Slot picker + booking form]
      T[Tracking] ~~~ R[Riders' board] ~~~ C[Co-op stats]
    end
    subgraph api [api/ · FastAPI]
      P[pricing.py + network.py<br/>Dijkstra by effort]
      J[jobs.py<br/>idempotent bookings]
      D[dispatch.py<br/>SKIP LOCKED claims, state machine]
      S[stats.py<br/>window functions]
      A[security.py<br/>PBKDF2 PINs, HMAC tokens, lockout]
    end
    K[(contract/contract.json<br/>map, tariff, cases, recorded responses)]
    B -- "POST /api/jobs + Idempotency-Key" --> J
    R -- Bearer token --> D
    C --> S
    J & D & S --> DB[(MySQL 8.4<br/>CHECK constraints, indexes)]
    P -. writes .-> K
    K -. imported by .-> Q
    K -. replayed by .-> E[Vitest + Playwright]
```

Design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer · **Stack:** React 19, JavaScript, SCSS (design tokens, light and dark), SVG, Vite, Vitest + Testing Library, Playwright + axe · Python, FastAPI, SQLAlchemy 2.0 Core, MySQL 8.4 (PyMySQL) with a SQLite fallback, Pydantic v2, pytest + Hypothesis

## 🧩 The problem

A cargo-bike courier in a hilly city has three problems a generic booking template does not solve:

- **Distance is the wrong price.** 1.34 km over Kirk Brow is harder work than 1.72 km round it. Senders should see why a job costs what it does, and riders should not be sent up hills a van would happily drive over.
- **Capacity is physical.** A two-hour slot has room for six two-wheeler jobs and two trike jobs. Two people booking the last place at once must not both get it, and a double-tapped "Book" button must not book twice.
- **Riders choose their work.** At 08:00 everyone taps "next job" at once. Nobody may get the same job as someone else, and nobody should end up with more than three in their bag.

## ✨ Features

**Website (`web/`)**
- **Contour map:** 14 places and 30 streets drawn in SVG over contour lines computed by marching squares. Cycleways, cobbles and the unrideable Castle Steps are styled differently. Every place is a keyboard-operable button: the first tap sets the pickup, the next the drop-off.
- **Live quote, shared by link:** the route, an elevation profile with the van route dashed behind it, a sentence explaining the detour ("We avoid Kirk Brow…"), and an itemised price ticket. The quote lives in the address (`/send?from=station&to=brewery&size=crate&kg=30`), so it can be shared. Bad values are repaired, not crashed on.
- **Booking:** day buttons skip Sundays, slots show the places left, and slots that are too soon or full are disabled. The error summary links to each field, GOV.UK style. One idempotency key is used per distinct booking, so a retry never books twice. A slot that fills while the form is open gets a clear message and a refreshed list.
- **Tracking:** codes are checked in the browser with the same check character as the API, forgiving lower case, spaces and O/0 mix-ups. The progress timeline uses `aria-current="step"`. Senders can cancel until a rider takes the job.
- **Riders' board:** PIN sign-in, "Take the next job", per-job Take / Collected / Delivered / Hand back buttons, and today's pay. Server conflicts appear in a live region.
- **Co-op page:** totals counted up with React Bits CountUp, a weekly table (SQL `RANK()`), and four weeks of deliveries with a seven-day average line plus an accessible data table.
- Works from 360 px, light and dark, `prefers-reduced-motion` respected (the self-drawing route and CountUp stop animating), with visible focus, a skip link and focus moved to the heading on each page change.

**API (`api/`)**
- **Routing:** Dijkstra over directed edges (climbing is only charged uphill) by *effort* = length × surface factor + 12 × climb, alongside the shortest-distance route. 42 of the 182 journeys take a different route when chosen by effort.
- **Bookings:** slot capacity is reserved with one conditional `UPDATE … WHERE booked < capacity`, backed by a `CHECK (booked <= capacity)` constraint. Each booking needs an `Idempotency-Key`, which is bound to a SHA-256 hash of the request: a replay returns the same job, and reusing a key for a different delivery is a 422.
- **Dispatch:** `claim_next` locks the rider's row (a per-rider limit of three jobs) and then takes the earliest eligible job with `SELECT … FOR UPDATE SKIP LOCKED`, express first within a slot. Every state change is a conditional `UPDATE` on (id, expected state, rider), and when it fails the API says why: not found (404), someone else's (403) or the wrong state (409).
- **Security:** PBKDF2-SHA256 PIN hashes, HMAC-signed expiring tokens, a lockout after five wrong PINs, and tracking codes with a check character.
- **Stats in SQL** that runs on MySQL 8 and SQLite: `RANK()`, a seven-day moving average, a running CO₂e total, and `LAG()` for the time between drops. Each figure is checked against a plain-Python recount.
- Ordered migrations with a version table, JSON request logs with request ids, `/api/metrics`, `/api/health`, OpenAPI at `/docs`, a Dockerfile and docker-compose.

## 🚀 Quick start

```bash
# API (SQLite file by default; set DATABASE_URL=mysql+pymysql://... for MySQL)
cd api && pip install -e ".[dev]" && steepside serve          # migrates, seeds, serves :8000
# Website, in another terminal
cd web && npm ci && npm run dev                               # http://localhost:5173, proxies /api
```

Or `docker compose up` for MySQL 8.4 plus the API. Sign in on the riders' page with any rider and the demo PIN `2468`. Sample tracking code: `SS-7HQ2M1`.

## 📟 Example output

Real output from the code in this repository.

**A quote from the CLI** (`steepside quote station brewery --size parcel --kg 4`), abridged:

```text
"route":    { "places": ["station", "market", "brewery"], "streets": ["Kirkgate", "Malt Street"],
              "distance_m": 1720, "climb_m": 20 }
"shortest": { "distance_m": 1340, "climb_m": 56, "streets": ["Kirk Brow"] }
```

The home page prices both options for a 4 kg parcel: **£12.91 over Kirk Brow and £10.80 on our route**. In this case avoiding the climb is also cheaper for the sender.

**The co-op stats** after seeding six weeks of history (`GET /api/stats`, recorded in the contract at a frozen clock): 862 deliveries, 1,453 km ridden, 364 kg of van CO₂e avoided at an assumed 250 g per van-km, **90.7% delivered inside the booked slot**, a median of 96.5 minutes between one rider's drops, and Joy Adeyemi top of the weekly table with 24 deliveries.

**Concurrency, on a real MySQL 8.4** (`./scripts/with-mysql.sh pytest -q` → `63 passed`):
- 30 parallel bookings for one six-place slot: exactly **6 succeed**, the rest get `409 slot_unavailable`, and `booked` ends at 6.
- Nine riders hammering "next job" at once: **no job handed out twice**, and no rider over three jobs.
- `EXPLAIN` shows the board query using `ix_jobs_status_slot`, and the `CHECK` constraint rejects overbooking even from raw SQL.

## 🏗 Project structure

```
cargo-bike-courier/
├── contract/contract.json      map, tariff, 12 price cases, recorded API responses
├── api/                        FastAPI service (its own pyproject.toml)
│   ├── src/cargo_bike_courier/
│   │   ├── network.py          Kelderby's streets, effort and shortest routing
│   │   ├── pricing.py          tariff and integer-pence pricing
│   │   ├── db.py               tables, constraints, ordered migrations
│   │   ├── slots.py            slot creation and race-safe capacity
│   │   ├── jobs.py             idempotent booking, tracking, cancelling
│   │   ├── dispatch.py         SKIP LOCKED claims and the delivery state machine
│   │   ├── stats.py            window-function SQL for the co-op page
│   │   ├── security.py         PINs, tokens, tracking codes, login lockout
│   │   ├── seed.py             deterministic riders and six weeks of history
│   │   ├── contract.py         writes contract/contract.json
│   │   ├── observability.py    JSON logs, request ids, metrics
│   │   ├── app.py, cli.py, config.py, errors.py
│   ├── tests/                  63 pytest tests (4 need MySQL)
│   └── scripts/with-mysql.sh   throwaway MySQL for local runs
├── web/
│   ├── src/lib/                kelderby.js, pricing.js (ports), terrain.js, api.js, router.jsx, quoteUrl.js, codes.js
│   ├── src/components/         CityMap, ElevationProfile, PriceTicket, Timeline, DailyChart, Layout, bits/
│   ├── src/pages/              Home, Send, Track, Riders, Coop, NotFound
│   ├── src/styles/             _tokens, _base, _layout, _components, _pages
│   ├── tests/                  38 Vitest tests
│   └── e2e/                    Playwright: axe on 7 pages × light/dark × desktop/phone, plus the main flows
└── docs/ARCHITECTURE.md, screenshots
```

## 🎯 Skills demonstrated

- **Designing from the subject:** an Ordnance Survey-style palette with courier hi-vis yellow, Overpass and Overpass Mono (a road-signage face for a road business), and a map that carries the product's main idea rather than decorating it.
- **Accessible, robust UI engineering:** keyboard-operable SVG, label-in-name compliance, an error summary with field links, live regions, focus management on route changes, reduced motion, and axe passing in both themes at phone and desktop widths.
- **State in the URL and resilient forms:** shareable quotes, repaired bad parameters, idempotent submissions, and graceful handling of network and conflict errors.
- **One source of truth across the stack:** the JavaScript pricing and routing are line-for-line ports tested against cases generated by the Python API, and the browser tests replay real recorded responses.
- **Back-end correctness under concurrency:** conditional updates, `SKIP LOCKED`, row locks and database constraints, proven with parallel tests on real MySQL.
- **SQL analytics:** window functions (`RANK`, moving averages, running totals, `LAG`) that run on both MySQL and SQLite, reconciled against independent Python.

## 🧪 Running tests

```bash
cd api && ruff check . && ruff format --check . && pytest -q          # 59 pass, 4 MySQL tests skipped
cd api && ./scripts/with-mysql.sh pytest -q                           # all 63 against MySQL 8.4
cd web && npm run lint && npm test && npm run build
cd web && PW_CHANNEL=chrome npm run e2e                               # 12 browser tests
```

After changing the API, regenerate the contract with `steepside contract`; `test_contract_file_is_up_to_date` fails until you do.

**Credits:** CountUp and FadeContent from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The split hero layout is inspired by 21st.dev community hero components, and the self-drawing route by MotionSites' scroll-story heroes; both were written from scratch here.

## 📄 License

MIT. Steepside Cargo Co-op, Kelderby and every person, business and street in this project are invented.
