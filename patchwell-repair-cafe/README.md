# 🧵 Patchwell Repair Café: Point at the Broken Part

A full-stack site for an invented repair café. Visitors pull a drawing of their toaster, lamp or jumper apart, press the part that's gone wrong, see how often it gets mended, and book half an hour with somebody who can do it. Volunteers work through the day on a bench board, and everything they write goes into a searchable ledger that feeds the odds. React and SCSS on the front, FastAPI and MongoDB behind it, and one recorded JSON contract that both sides test against.

![Front page: a toaster pulled apart by a slider](docs/home.png)

| What's broken? | The bench board (dark) |
|---|---|
| ![An exploded radio with the volume knob picked out](docs/mend.png) | ![Five volunteers and their jobs for the day](docs/bench-dark.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph web [web/: React 19 + Vite + SCSS]
      M[What's broken?<br/>exploded drawings] --> B[Book] --> T[Ticket]
      L[Fix ledger]
      V[Bench board]
    end
    web -- /api JSON --> A[FastAPI]
    A --> N[benches.py<br/>least flexible first]
    A --> G[ledger.py + odds.py<br/>search, shrunk odds]
    N -->|one atomic update| S[(slots<br/>booking inside)]
    N -->|finished job| R[(repairs)]
    G --> R
    C[[contract/examples.json]] -. recorded from .-> A
    C -. replayed by .-> web
```

The design decisions, the alternatives I rejected and the limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer (full stack) · **Stack:** React 19, JavaScript, SCSS, SVG, Vite, Vitest + Testing Library, Playwright + axe · Python, FastAPI, Pydantic, PyMongo, MongoDB 8 (mongomock locally), pytest + Hypothesis

## 🧩 The problem

1. **People don't know the word for what's broken.** "Relay latch" means nothing to somebody whose toast won't stay down. A booking form that asks for a category gets "other".
2. **Some trips are wasted.** A kettle's sealed element can almost never be mended. It's kinder to say so before the bus ride.
3. **The versatile volunteer gets used up.** If lamps go to whoever is first on the list, the one person who can also restring a radio is busy when the radio arrives.

## ✨ Features

- **Six exploded drawings** (toaster, kettle, lamp, radio, chair, jumper), drawn by hand in SVG. A slider pulls them apart. Press a part, or pick the sentence that sounds like yours: "it hums but never boils".
- **Honest odds.** Ten buttons, sewn on for the ones that get mended. The words change with the evidence, and small samples are labelled as small.
- **Booking that can't double-book.** A retry after a lost connection gets the same ticket back. If a time has just gone, the free ones are offered as buttons.
- **No contact details.** A ticket number and a short code, shown once. The database keeps only a hash of the code.
- **A bench board** for volunteers: start a job, say how it went, and the ledger and the odds update.
- **A searchable ledger** of 1,618 invented repairs, including the failures. Filters, search and page are in the address.
- **Accessible and responsive:** the drawings are a shortcut, and the list beside them does the same job by keyboard and screen reader. Works from 320 px, in light and dark, and the motion stops when asked. Axe runs on every page in both themes.

## 🚀 Quick start

```bash
make install          # venv with the API, npm ci for the site
make api              # in-memory API with three years of repairs on :8000
make web              # Vite on :5173, proxying /api
```

Demo credentials (invented data, in-memory only): bench code `PATCH-BENCH-2027`, ticket `PC-4417` with code `WREN-7K2M`. For real MongoDB: `BENCH_TOKEN=choose-one docker compose up`.

## 📊 Key insights

Output of `make report`:

```text
People served per session (30 benches, 600 simulated sessions)

bookings   first on the list   least flexible first   best possible
      20               16.91                  17.53           18.34
      25               20.11                  20.91           22.03
      30               22.34                  23.23           24.45
      40               25.28                  25.98           26.77

Predicting the next 20 sessions' repairs (log loss, lower is better)

history         item rate   raw part rate   shrunk part rate
  4 sessions       0.5045          0.6937             0.4872
 12 sessions       0.4888          0.5220             0.4589
 58 sessions       0.4727          0.4244             0.4232
```

- **Giving each job to the volunteer who can do the fewest other things** serves 3 to 4% more people, for one extra field in an index. "Best possible" knows every booking in advance, which nobody does. The rule closes roughly 40% of that gap.
- **Raw success rates are worse than useless at first.** After four sessions, "two out of two, so 100%" predicts worse than ignoring the part altogether. Pulling each part towards its item's average fixes that.
- **After two years it hardly matters.** With 58 sessions of history the two are level. Shrinkage pays at the start and for rare parts.

## 🏗 Project structure

```text
patchwell-repair-cafe/
├── api/
│   ├── src/patchwell_repairs/
│   │   ├── app.py            # routes, bench code, error envelope, request ids
│   │   ├── benches.py        # booking, tickets, the volunteers' day
│   │   ├── ledger.py         # search, totals, odds for each part
│   │   ├── odds.py           # beta-binomial shrinkage and intervals
│   │   ├── catalogue.py      # six things, their parts, symptoms and mends
│   │   ├── db.py             # validators, indexes, versioned migrations
│   │   ├── evaluate.py       # both ideas measured against the obvious alternative
│   │   ├── seed.py, notes.py # three years of invented history
│   │   └── cli.py            # serve, report, export-contract
│   └── tests/                # 57 tests + 10 that need a real MongoDB (run in CI)
├── web/
│   ├── src/drawings/         # the exploded drawings, as data
│   ├── src/components/       # Exploded, Odds, Layout, Status, bits/
│   ├── src/pages/            # Home, Mend, Book, Ticket, Ledger, Bench, NotFound
│   ├── src/styles/           # tokens, base, layout, controls, drawing, pages
│   ├── tests/                # 46 Vitest tests + the shared contract fake
│   └── e2e/                  # Playwright + axe, desktop and phone
├── contract/examples.json    # responses recorded from the real API
└── docs/                     # ARCHITECTURE.md, screenshots
```

## 🎯 Skills demonstrated

- **Interaction design from the subject:** an interface built around what a visitor can point at.
- **Accessibility as a test, not a hope:** axe on every page in both themes, keyboard journeys, focus moved to errors and new pages, and text behind every picture.
- **Forms that recover:** a stable idempotency key per set of answers, alternatives offered on a clash, and errors beside the field.
- **A contract between front and back:** recorded from the real API, checked for staleness there, replayed by unit and browser tests here. A test also holds the drawings to the API's list of parts.
- **MongoDB used properly:** single-document atomic updates, `$jsonSchema` validators, partial unique indexes, index order proven with `explain`, and races run against a real server in CI.
- **Measurement over claims:** both clever ideas are compared with the simple version, including where they stop helping.

## 🧪 Running tests

```bash
cd api && pytest -q                       # set MONGO_URL for the real-server tests
cd api && ruff check . && ruff format --check .
cd web && npm run lint && npm test && npm run build
cd web && PW_CHANNEL=chrome npm run e2e   # 12 browser tests on desktop and phone
```

## 🙏 Credits

The number counter and the stretchy slider are adapted from [React Bits](https://github.com/DavidHDev/react-bits) (CountUp and ElasticSlider, MIT + Commons Clause, © David Haz). The split hero with one object as its subject was inspired by layouts on [MotionSites](https://motionsites.ai) and hero components on [21st.dev](https://21st.dev), written from scratch in this project's SCSS. Fonts: League Spartan and Commissioner (SIL Open Font License).

## 📄 License

MIT. Patchwell, its volunteers, visitors and repairs are invented. Nothing is sent anywhere beyond the demo's own API, and weights are rough estimates. Please don't use the drawings as repair instructions for anything that plugs in.
