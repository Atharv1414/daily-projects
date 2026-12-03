# 🥫 Wendlecombe Food Bank: Shelf, Referrals and Parcels

A full-stack website and stock system for an invented community food bank. The public site shows the shelves as they really are today (each category's days of cover, counted from what came in and what went out), turns shortages into a shareable shopping list for churches and schools, and explains how referrals work. Behind a volunteer sign-in, the same system weighs in donations idempotently, packs three-day emergency parcels from referral vouchers in first-expiry-first-out order, applies dietary substitutions, and holds households who have reached their allowance for a coordinator. React 19 + SCSS on the front, FastAPI + MongoDB behind, with one recorded JSON contract that both sides test against.

![Home page: the shelf with ten compartments and the needs list](docs/home.png)

| Give food (dark mode, shared shopping list) | Volunteer desk on a phone: pick list in date order |
|---|---|
| ![Give food page in dark mode](docs/give-dark.png) | ![Phone view of a parcel pick list](docs/phone-pack.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph Browser
        P[Public pages<br/>shelf, give, help, impact] --> A[api.js]
        V[Volunteer desk<br/>pack, weigh in, stock] --> A
    end
    A -- /api JSON --> F[FastAPI routes<br/>auth roles, validation]
    F --> I[Inventory<br/>idempotent intake, FEFO, write-offs]
    F --> S[ParcelService<br/>vouchers, review rule, pack, cancel]
    F --> R[Analytics<br/>aggregation pipelines]
    I --> M[(MongoDB<br/>validators, partial indexes)]
    S --> M
    R --> M
    C[[contract/examples.json]] -. recorded from .-> F
    C -. replayed by .-> T[Vitest + Playwright]
```

More detail, design decisions and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer / Software Engineer · **Stack:** React 19, JavaScript, SCSS (tokens, light and dark), SVG, Vite, Vitest + Testing Library, Playwright + axe · Python, FastAPI, Pydantic v2, PyMongo, MongoDB 8 (`$jsonSchema` validators, partial and unique indexes, conditional updates, aggregation pipelines), mongomock, pytest + Hypothesis, Docker.

## 🧩 The problem

A small food bank runs on donated food it cannot order, volunteers who change every shift, and households who need help today. Three questions come up constantly: *What should people donate this week?* (supermarket trolleys fill with pasta while milk and toiletries run out), *what goes in this family's parcel, and which tins first?* (giving the earliest-dated food first keeps waste down, but best-before is not use-by, and dietary needs mean substitutions), and *is this the third parcel this household has needed in six months?* (that is the moment to offer longer-term help, which needs a coordinator, not a volunteer at the door). The system has to be safe when two volunteers pack at once, when a phone retries a donation on a flaky connection, and when a crash happens half way through packing.

## ✨ Features

**Public site**
- **The shelf:** ten compartments drawn in SVG, filled with tins in proportion to days of cover (four weeks fills one), each with a shelf-edge ticket stating days left and a plain-English status. Counted live from the API.
- **Give food:** the most-needed products (from urgent and low categories, most urgent first) as a checklist; the shopping list is kept in the address (`?list=tea,uht-milk`) so a link can be shared or printed; drop-off points and a short "please do not give" list.
- **Get help:** three-step referral explainer, opening times, FAQ, and a parcel calculator that shows what a household receives (a port of the API's rules, tested against templates recorded from the API).
- **Our year:** weekly parcels and kilograms in and wasted as SVG charts, donation sources, and the same figures as a table.

**Volunteer desk** (demo codes on the sign-in form)
- **Pack parcels:** today's valid referrals; choose one to get a pick list naming the batch, quantity and best-before date of every item, with past-best-before items flagged for a check, substitutions labelled and shortages listed; pack, then mark collected.
- **Coordinator review:** a household on its fourth parcel in 182 days is held with an explanation; only a coordinator can approve it.
- **Weigh in donations:** multi-row form with field-level errors and focus on the first problem, an `Idempotency-Key` per donation, and a receipt that lists anything refused for being past policy.
- **Stock check:** batches in use-first order with category and date-window filters and pagination, all in the address.

**API**
- **First-expiry-first-out allocation** with conditional `$inc` updates (`quantity >= n`), retried on contention, so stock can never go negative even with concurrent packers (proved against a real MongoDB in CI).
- **Best-before policy:** each category has a grace period (tins 90 days, cereal 30, milk none); stock is ordered by `usable_until`, and intake rejects anything already beyond it with a reason.
- **Idempotent intake:** a unique sparse index on the key, a payload hash to detect key reuse with different contents (409), and self-repair of a donation interrupted between its two writes.
- **Packing without transactions:** claim voucher, allocate, insert parcel, each a single-document conditional write; any failure puts the stock back and reopens the voucher. Cancelling a parcel returns its food to the shelf.
- **Roles:** volunteer and coordinator bearer tokens compared as SHA-256 digests in constant time; demo tokens only work with the in-memory database.
- **Operations:** versioned migrations, `$jsonSchema` validators, JSON logs with request ids and `Server-Timing`, a uniform error envelope, OpenAPI docs at `/docs`, Dockerfile and docker-compose with MongoDB 8.
- **Seeded history:** twelve weeks of donations, referrals, parcels and write-offs simulated day by day through the same parcel code (840 parcels, 3,755 batches, 407 donations, 102 write-offs).

## 🚀 Quick start

```bash
make install            # venv + editable API, npm ci
make api                # terminal 1: in-memory API on :8000 with seeded history
make web                # terminal 2: http://localhost:5173
```

Sign in to the volunteer desk with `wendlecombe-demo-volunteer` or `wendlecombe-demo-coordinator`. To use a real database: `WFB_VOLUNTEER_TOKENS=... WFB_COORDINATOR_TOKENS=... docker compose up`.

## 📟 Example output

Real responses from the seeded API, as recorded in `contract/examples.json` (as of 3 December 2026):

```text
Shelf: urgent  Toiletries (0.0 days), UHT milk (0.1), Tinned fruit & custard (1.4), Tea & coffee (1.5)
       ok      Tinned meat & fish (12.4)
       plenty  Tinned veg & beans (29.4), Soup (33.0), Breakfast cereal (45.7), Sauces (100.8), Pasta & rice (109.2)
Last 12 weeks: 807 parcels, 2,012 people, 9,106 kg donated, 509 kg written off (5.6%)
```

Packing a vegetarian parcel for two adults and a child (`POST /api/parcels`):

```text
P00841  WFB-8P44-X4LA  2 adults, 1 child, vegetarian  20 of 22 items, 8.52 kg
  Tinned meat & fish   0/3   (no vegetarian stock)
  Tinned veg & beans   3/3   instead of tinned protein: 3 x Chopped tomatoes 400g, best before 28 Nov 2026 (past best-before)
  Tinned veg & beans   5/5   4 x Chopped tomatoes 400g (28 Nov), 1 x Baked beans 415g (12 Dec)
  short: UHT milk: 1 short, Toiletries: 1 short
```

A household over its allowance (`409`):

```json
{"error": {"code": "needs_review", "message": "this household has had 4 parcels in the last 182 days; a coordinator should talk to them and the referrer about longer-term support", "details": [{"limit": 3, "redemptions_in_window": 4}]}}
```

A donation with one out-of-policy line (`201`):

```json
{"id": "D00408", "items": 10, "kilograms": 6.58, "rejected": ["2 x Custard 400g: best before 01 Jun 2026 is beyond the 90-day limit for tinned fruit & custard"], "replayed": false}
```

## 🏗 Project structure

```text
wendlecombe-food-bank/
├── api/
│   ├── src/wendlecombe_food_bank/
│   │   ├── catalogue.py      categories, grace periods, items, diets, parcel template, substitutions
│   │   ├── models.py         Pydantic request/response models (the contract)
│   │   ├── db.py             connection, validators, indexes, migrations
│   │   ├── inventory.py      intake, FEFO (LiveStock / SnapshotStock), shelf view, write-offs
│   │   ├── parcels.py        vouchers, review rule, plan, pack with rollback, collect, cancel
│   │   ├── analytics.py      weekly statistics with aggregation pipelines
│   │   ├── seed.py           day-by-day simulation of twelve weeks
│   │   ├── app.py            FastAPI routes and roles
│   │   ├── cli.py            serve, seed-stats, export-contract
│   │   ├── config.py, errors.py, observability.py
│   ├── tests/                72 pytest tests (4 need a real MongoDB)
│   ├── Dockerfile, pyproject.toml, .ci-databases
├── web/
│   ├── src/                  router, api client, pages, volunteer tabs, components, lib, styles
│   ├── tests/                35 Vitest tests replaying the contract
│   └── e2e/                  Playwright: axe in light and dark, desktop and phone, main flows
├── contract/examples.json    recorded API responses shared by both test suites
├── docs/                     ARCHITECTURE.md, screenshots
└── Makefile, docker-compose.yml
```

## 🎯 Skills demonstrated

- **Front-end craft:** a designed site rather than a component demo: a palette and type pairing taken from the subject (shelving, shelf-edge tickets), an SVG data illustration that carries real numbers, responsive layouts from 360 px, light and dark themes, and print styles for the shopping list.
- **Accessibility as a test, not a promise:** axe runs on every page and every volunteer tab in both colour schemes on desktop and phone; keyboard-operable tabs with arrow keys, focus moved to the heading on navigation and to the first invalid field on a failed form, live regions for results, tables behind every chart.
- **State in the URL:** shopping lists, filters, tabs, pagination and the selected voucher are all shareable links handled by a small History API router.
- **Contract testing across the stack:** the API records real responses; the API test fails if they drift; Vitest and Playwright replay them, and the client's port of the parcel rules is checked against templates recorded from the server.
- **Data integrity without transactions:** conditional single-document updates, ordering of writes so each can be undone, idempotency keys with payload hashing, self-repairing retries, and validators as a last line of defence.
- **Using MongoDB for what it is good at:** partial and sparse indexes designed for the actual queries, `$jsonSchema` validation, atomic counters, aggregation pipelines over denormalised week keys, and real-server tests for index use and concurrency.

## 🧪 Running tests

```bash
cd api && pytest -q                      # 68 pass, 4 skipped without MongoDB
MONGO_URL=mongodb://localhost:27017 pytest -q -m mongo
cd web && npm run lint && npm test && npm run build
cd web && PW_CHANNEL=chrome npm run e2e  # or plain `npm run e2e` with Playwright's browser
```

## 📄 License

MIT. See [LICENSE](LICENSE). Wendlecombe and its food bank are invented; every household, voucher and donation is synthetic.
