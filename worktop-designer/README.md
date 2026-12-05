# 🪵 Ashgrove Joinery: Worktop Designer

A full-stack website for an invented Sheffield joinery workshop that makes solid timber kitchen worktops. Customers draw a straight, L or U-shaped worktop, place the sink and hob, and immediately see **how their pieces will be cut from the workshop's 3 m and 4 m boards**, because that, not the area, is what drives the price. They save a quote, revise it as often as they like, and book a week in the workshop diary. The React front end and the FastAPI + MySQL back end run the **same pricing engine**, kept identical by one shared JSON contract that both test suites replay.

![Home page](docs/home-desktop.png)

| Designer (U-shape in walnut) | Saved quote with the workshop diary (dark mode) |
|---|---|
| ![Designer](docs/designer-desktop.png) | ![Quote](docs/quote-dark-desktop.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph Browser["web/ (React 19 + SCSS)"]
        UI[Designer, Quote, Timbers,<br/>Lead times pages] --> ENG[engine.js<br/>validate, nest, price]
        UI <-->|design in the URL| URL[(Address bar)]
    end
    subgraph Server["api/ (FastAPI)"]
        R[Routes + error envelope] --> P[pricing.py / nesting.py / design.py]
        R --> Q[quotes.py<br/>revisions, If-Match]
        R --> W[workshop.py<br/>capacity, window functions]
        Q --> DB[(MySQL 8.4<br/>or SQLite)]
        W --> DB
    end
    UI -->|/api JSON| R
    C[[contract/contract.json<br/>catalogue, 19 pricing cases,<br/>recorded responses]]
    P -. recorded by .-> C
    C -. replayed by .-> ENG
    C -. replayed by .-> E2E[Playwright + axe]
```

Design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer / Software Engineer · **Stack:** React 19, JavaScript, SCSS (design tokens, light + dark), hand-drawn SVG, Vitest + Testing Library, Playwright + axe · Python, FastAPI, SQLAlchemy 2.0 Core, MySQL 8.4 (CHECK constraints, conditional updates, window functions, EXPLAIN-verified indexes), SQLite fallback, Pydantic v2, Hypothesis, Docker.

## 🧩 The problem

Small joinery workshops lose hours to quoting. A customer emails a sketch, someone works out which boards the pieces come out of, adds cut-outs, joints and delivery, and sends a PDF; then the customer moves the hob and it starts again. Customers, meanwhile, cannot see why a 2,990 mm worktop costs £126 more than a 2,960 mm one. This site lets the customer do the drawing, shows the board layout that explains the price, keeps every revision, and turns an accepted quote into booked bench time without anyone double-booking the week.

## ✨ Features

**Website (web/)**
- **Designer:** shape picker, measurements, four timbers with procedurally drawn grain, thickness, edge profile, finish, up to eight cut-outs, delivery postcode and fitting. Everything is checked as you type, with the reason shown next to the field (cut-out 150 mm from an end, 100 mm between cut-outs, sinks need 560 mm depth, piece length limits, postcodes we cannot reach, fitting outside our area).
- **Live shop drawing:** a to-scale SVG plan with grain direction, joints, front edges, cut-outs and pencil-blue dimension lines, plus a text description for screen readers.
- **Board nesting:** the boards you will pay for, with each piece laid on them and the offcut hatched, and an itemised price ticket with VAT and deposit.
- **The design lives in the address bar**, so a drawing can be bookmarked, shared or reloaded. Editing a saved quote carries its reference and revision.
- **Quote page:** revision history, price, and a 12-week workshop diary where weeks that are too soon or too full for this job are disabled; booking sends an `Idempotency-Key` and recovers gracefully if another job takes the week first.
- **Timber guide** and **lead-times** pages; a 404 page; an engineering-drawing title block as the footer.
- Works from 360 px, keyboard operable with visible focus, respects reduced motion, light and dark themes, no layout library or UI kit.

**API (api/)**
- `POST /api/price`, `POST /api/quotes`, `GET/PUT /api/quotes/{ref}` (revisions with `If-Match`), `POST /api/quotes/{ref}/booking` (idempotent), `GET /api/workshop/weeks` (capacity report), `GET /api/workshop/quotes`, `GET /api/catalogue`, `GET /api/health`; OpenAPI docs at `/docs`.
- **Concurrency without read-then-write:** a revision is saved with `UPDATE … WHERE current_revision = :expected`; a booking reserves hours with `UPDATE … SET booked = booked + :h WHERE booked + :h <= capacity`. A database `CHECK (booked_tenths <= capacity_tenths)` backs this up.
- **Idempotent bookings:** a unique idempotency key per booking; a retry (even two racing retries) returns the original booking with `200` instead of booking twice.
- **Ordered migrations** recorded in `schema_migrations`; migration 2 adds a `(status, updated_at)` index proven with `EXPLAIN` on MySQL.
- One JSON error envelope for every failure (`design_invalid`, `invalid_request`, `stale_revision`, `quote_locked`, `week_full`, `week_not_offered`, `idempotency_conflict`, `not_found`), structured JSON request logs with request ids and timings, settings from the environment, Dockerfile and docker-compose with MySQL.

## 🚀 Quick start

```bash
make install            # Python venv + npm ci
make api                # API on :8000 with seeded demo data (SQLite)
make web                # site on http://localhost:5173, proxying /api
# or with MySQL:  docker compose up   then   make web
```

## 📟 Example output

Pricing a U-shaped walnut worktop from the CLI (`ashgrove price design.json`), real output:

```text
  blank 4000 x 620: A 3000 (offcut 980 mm)
  blank 3000 x 620: C 1280, B 1180 (offcut 496 mm)
  waste 22.0%
  American black walnut blank 4000 x 620 x 40 mm                £777.00
  American black walnut blank 3000 x 620 x 40 mm                £582.75
  Corner joint, bolted and aligned                              £190.00
  Hob                                                            £65.00
  Undermount sink + drainer grooves                             £145.00
  Full bullnose edge, 5460 mm                                    £65.52
  Hardwax oil, satin                                             £60.93
  Pallet courier, mainland England and Wales                     £95.00
  VAT                                                           £396.24
  Total                                                       £2,377.44
  workshop time 17 h
```

The live API with seeded demo data (`ASHGROVE_TODAY=2026-12-07`), creating that quote and asking which weeks can take 16.9 hours:

```text
$ curl -s localhost:8000/api/health
{"status":"ok","version":"1.0.0","database":"sqlite"}
$ curl -s -X POST localhost:8000/api/quotes -d '{"design": …, "customer": …}'   ->  AJ-MJS5NK, revision 1, 237744 pence, 170 tenths of an hour
$ curl -s "localhost:8000/api/workshop/weeks?count=6&hours_tenths=169"
{ "today": "2026-12-07", "earliest_offered": "2026-12-28", "first_fit": "2027-01-04",
  "weeks": [ { "week_start": "2026-12-07", "booked_tenths": 1100, "cumulative_booked_tenths": 1100, "rolling_avg_booked_tenths": 1100, "offered": false, … },
             { "week_start": "2026-12-14", "booked_tenths": 1067, "cumulative_booked_tenths": 2167, "rolling_avg_booked_tenths": 1084, … }, … ] }
{"level": "INFO", "logger": "ashgrove", "msg": "request", "request_id": "16406b6b6e28", "method": "GET", "path": "/api/workshop/weeks", "status": 200, "ms": 1.1}
```

The "why 30 mm costs £126" example on the home page is computed live by the same engine: a 2,960 mm oak run fits one 3,000 mm board (1.4% offcut, £378); at 2,990 mm it needs a 4,000 mm board (25.3% offcut, £504).

## 🏗 Project structure

```text
worktop-designer/
├── contract/contract.json      catalogue + 19 pricing cases + recorded API responses (shared by both sides)
├── api/
│   ├── src/worktop_designer/
│   │   ├── catalogue.py        prices and workshop rules (integer pence, mm)
│   │   ├── design.py           Pydantic request models, cut list, validation with stable codes
│   │   ├── nesting.py          first-fit-decreasing onto boards, then shrink boards
│   │   ├── pricing.py          itemised price, VAT, deposit, bench hours
│   │   ├── quotes.py           create / revise (If-Match) / book (idempotent, conditional updates)
│   │   ├── workshop.py         capacity weeks, lead time, window-function report
│   │   ├── db.py               schema, CHECK/UNIQUE constraints, ordered migrations
│   │   ├── app.py              FastAPI routes + error envelope
│   │   ├── contract.py, seed.py, cli.py, config.py, observability.py, errors.py
│   ├── tests/                  60 pytest tests (5 need MySQL: concurrency, CHECK, EXPLAIN)
│   ├── scripts/with-mysql.sh   throwaway MySQL server for local runs
│   └── Dockerfile
├── web/
│   ├── src/lib/engine.js       the same engine in JavaScript
│   ├── src/components/         PlanDrawing, NestingStrip, PriceTicket, CapacityChart, Grain, …
│   ├── src/pages/              Home, Designer, Quote, Timbers, Workshop, NotFound
│   ├── src/styles/             tokens, base, layout, components, pages (SCSS)
│   ├── tests/                  43 Vitest tests (contract replay, URL state, pages)
│   └── e2e/site.spec.js        Playwright + axe, desktop and phone
├── docker-compose.yml, Makefile
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Front end:** a multi-page React site with no UI kit: hand-drawn SVG drawings to scale, procedural timber grain, a 360 px-to-desktop layout in layered SCSS with design tokens, light and dark themes, URL as state, accessible forms (field-level errors with `aria-describedby`, live region for the price), and axe-clean pages in both themes.
- **One source of truth across languages:** pricing written twice (Python and JavaScript) but proven identical by a recorded contract that both test suites replay, and a test that fails if the contract goes stale.
- **Back-end engineering:** optimistic concurrency with `If-Match`, conditional updates instead of read-then-write, idempotency keys that survive racing retries, database constraints as the last line of defence, ordered migrations, and indexes verified with `EXPLAIN` on MySQL 8.4.
- **Testing at every level:** 60 API tests (unit, Hypothesis properties for nesting and rounding, API integration, real-MySQL concurrency), 43 component and unit tests, and 8 browser tests covering the whole draw → save → book journey on desktop and phone.
- **Product thinking:** the site explains its own price, which is exactly the question customers ask a joiner.

## 🧪 Running tests

```bash
cd api && pytest -q                                   # SQLite; MySQL-only tests skip
cd api && ./scripts/with-mysql.sh pytest -q           # all 60 against a throwaway MySQL 8.4
cd web && npm run lint && npm test && npm run build
cd web && PW_CHANNEL=chrome npm run e2e               # Playwright + axe, desktop and phone
```

## 📄 License

MIT, see [LICENSE](LICENSE). Ashgrove Joinery is invented; prices are illustrative.
