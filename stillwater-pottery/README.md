# 🏺 Stillwater Pottery: Kiln Diary, Firing Planner and Glaze Wall

A full-stack site for a fictional community pottery in Yorkshire. The heart of it is a
firing planner that answers the question kiln controllers never do: **what cone will
this programme actually earn?** A cone is bent by heatwork — temperature *and* time —
so the same cone 6 glaze bends at 1,205 °C on a slow climb and needs 1,234 °C on a
fast one. The planner integrates the whole programme, names the cone, and flags the
places where the firing will crack or underfire the work.

Behind it is a FastAPI service on MongoDB that runs the kiln diary: members book
shelf space by the litre, and a kiln can never be overbooked, however many people
press the button at once.

![The firing planner: a programme drawn against time with the cones it will reach](docs/planner.png)

![The glaze wall: every glaze poured over every other at cone 6](docs/glazes.png)

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph Browser["web/ — React 19, SCSS"]
      PL[Firing planner<br/>graph + verdict]
      GL[Glaze wall<br/>23 x 23 pairs]
      DI[Kiln diary<br/>booking form]
    end
    subgraph Shared["contract/ — read by both sides"]
      RB[kiln-rules.json<br/>cones, limits, kilns, booking rules]
      FX[firing-cases.json<br/>glaze-library.json<br/>generated fixtures]
    end
    subgraph API["api/ — FastAPI"]
      FM[firing.py<br/>heatwork model]
      GZ[glazes.py<br/>layering model]
      SV[service.py<br/>studio rules]
      RP[repository.py<br/>conditional updates]
    end
    MG[(MongoDB 8<br/>firings, glazes, receipts)]
    PL --> RB
    GL --> RB
    DI --> RB
    FM --> RB
    GZ --> RB
    FX -. asserted by both test suites .-> PL
    FX -. asserted by both test suites .-> FM
    DI -->|POST with Idempotency-Key| SV --> RP --> MG
    SV --> FM
    SV --> GZ
```

Design decisions, the models' limitations and the trade-offs are in
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer (full stack) · **Stack:** React 19, JavaScript, SCSS,
Vite, Vitest, Playwright + axe · FastAPI, Pydantic v2, PyMongo, MongoDB 8, pytest,
Hypothesis

## 🧩 The problem

Stillwater has three kilns, forty members and one technician. Two things go wrong
every term:

1. **Underfired glaze.** A member sets the controller to 1,222 °C because that is the
   number on the cone 6 box, climbs the last stretch at 150 °C an hour, and takes out
   dry, rough pots. The kiln did what it was told; the clay did not get the heatwork.
2. **An overbooked kiln.** Space is agreed on a paper list on the door. Two members
   write down the same shelf, and somebody's work comes back out unfired.

## ✨ Features

- **A firing planner that models heatwork.** Enter the programme as the controller
  takes it (climb to, rate, hold). The site integrates `exp(−Ea/RT)` minute by minute
  and reports the cone earned, the position on the cone scale to two decimals, the
  total hours, and how far the peak sits above what that cone needs at that rate.
- **Warnings a technician would give.** Racing through the quartz inversion
  (550–600 °C), a glaze firing with no soak, a programme that reaches no cone at all —
  each tied to the step that caused it.
- **The glaze wall.** Every glaze poured over every other at the chosen cone, 529
  predicted tiles, each a keyboard-reachable button that says in words what it shows.
  Run risk from the combined flux, crawl risk from two stiff layers, and a plain
  refusal when a glaze is not rated for the cone.
- **A kiln diary that cannot be overbooked.** One conditional `update_one` per
  booking: status still open, this member not already in the load, enough litres left.
  The database decides, not the application.
- **Idempotent bookings.** An `Idempotency-Key` header and a receipts collection with a
  unique `_id`, so a retried request returns the first booking instead of taking the
  space twice.
- **One rulebook, two implementations, one set of fixtures.** `contract/kiln-rules.json`
  is read by the website and the API. The Python model generates
  `contract/firing-cases.json`, and both test suites assert the same numbers for the
  same programmes, so the two copies cannot drift apart unnoticed.
- **Built to be used by everybody.** Works from 360 px, keyboard operable, visible
  focus, reduced motion respected, an error summary that takes focus, light and dark,
  and axe clean on every page in both schemes on desktop and phone.

## 🚀 Quick start

```bash
cd web && npm install && npm run dev        # the site, with bundled demo data
```

```bash
cd api && pip install -e ".[dev]" && uvicorn stillwater_api.app:app --reload
```

The website works with no server at all: the diary falls back to a generated demo
diary, and the firing and glaze models run in the browser. The API is the authority
for anything that gets written down.

## 📟 Example output

What the model says about the same cone 6 programme at three ramp rates — real output
from `api/`:

| Final ramp | Peak needed for cone 6 |
|---|---|
| 15 °C/h | 1,204.6 °C |
| 60 °C/h (the figure on the box) | 1,222.0 °C |
| 150 °C/h | 1,233.7 °C |

That 29 °C spread is the whole point of the project, and it matches the spread in the
published Orton tables, which is what the model is calibrated against.

The studio's own glaze programme, as the planner reports it:

```
cone earned        Cone 6
on the cone scale  6.59
start to peak      12.0 h
peak               1222 °C
warnings           none
```

Rush the same firing — 250 °C/h through the inversion, no soak — and the peak is
identical while the result is not:

```
cone earned        Cone 5          (1222 °C is 24.8 °C short of cone 6 at this rate)
on the cone scale  5.68
start to peak      6.5 h
warnings           250 C/h through the quartz inversion (550-600 C)
                   a glaze firing wants at least 10 minutes at the top
```

## 🏗 Project structure

```
stillwater-pottery/
├── contract/                  # the rulebook and the fixtures both sides read
│   ├── kiln-rules.json        # cones, ramp limits, kilns, booking rules
│   ├── firing-cases.json      # generated: expected results for six programmes
│   ├── glaze-library.json     # generated: the catalogue and eight layer cases
│   └── demo-diary.json        # generated: a diary so the site runs with no API
├── api/
│   ├── src/stillwater_api/
│   │   ├── contract.py        # loads and validates the rulebook
│   │   ├── firing.py          # the heatwork model and cone calibration
│   │   ├── glazes.py          # the catalogue and the layering model
│   │   ├── repository.py      # conditional updates, receipts, aggregation
│   │   ├── service.py         # studio rules: cones, members, glaze fit
│   │   ├── db.py              # validators, indexes, seeded diary
│   │   ├── models.py config.py errors.py app.py
│   └── tests/                 # 88 pytest cases (7 need a real MongoDB)
├── web/
│   ├── src/lib/               # the same two models, in the browser
│   ├── src/components/        # graph, segment table, glaze wall, booking form
│   ├── src/pages/             # studio, planner, glazes, diary
│   └── tests/ e2e/            # 60 Vitest, 30 Playwright (axe, light and dark)
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **A domain modelled properly, not decorated.** The planner is not a form that posts
  numbers: it is a physical model, calibrated against published tables, with its
  limitations written down.
- **One contract, two runtimes, kept honest by fixtures.** Duplicating a model in
  Python and JavaScript is a liability unless something enforces agreement; here the
  generated fixtures are asserted by both test suites.
- **Correctness under concurrency, in the database.** Capacity lives in the filter of
  a single atomic update, with a real-server test that fires 24 bookings at a 220
  litre kiln from 12 threads and asserts exactly 20 succeed.
- **Idempotency done properly** — a unique receipt key, with the replay marked in the
  response rather than silently swallowed.
- **Accessibility as an engineering requirement**, not a coat of paint: axe on every
  page in light and dark, desktop and phone; an error summary that takes focus; a
  529-cell grid where every cell has a sentence.
- **Front-end judgement.** Original SVG drawings, a palette chosen so that warm colour
  on the page always means a real glaze, and an entrance animation that moves rather
  than fades, because a half-faded heading fails colour contrast while it is arriving.

## 🧪 Running tests

```bash
cd api && pytest -q                 # 81 pass, 7 need MONGO_URL (CI sets it)
cd web && npm test                  # 60 Vitest
cd web && PW_CHANNEL=chrome npm run e2e   # 30 Playwright, axe in light and dark
```

```
api  81 passed, 7 skipped
web  Tests  60 passed (60)
e2e  30 passed (27.9s)
```

## 🙏 Credits

Motion components adapted from [React Bits](https://github.com/DavidHDev/react-bits)
(MIT + Commons Clause, © David Haz): `CountUp` on the figures and `FadeContent` on the
studio sections, both rewritten in plain JavaScript and CSS and both silent under
`prefers-reduced-motion`. The rail-and-workbench layout was drawn after looking at
community navigation patterns on [21st.dev](https://21st.dev); the SCSS, tokens,
drawings and copy are original.

## 📄 License

MIT — see [LICENSE](LICENSE). Stillwater Pottery, its kilns, its glaze recipes and its
members are invented; nothing typed into the site is sent anywhere.
