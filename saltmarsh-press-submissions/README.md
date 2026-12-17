# 🌾 Saltmarsh Press: Open Submissions and Blind Reading

A full-stack site for an invented independent publisher on the Essex coast. Writers send their opening pages through a three-step form and check progress with a private token. Volunteer readers claim manuscripts from a blind queue and score them on a rubric. Editors work from a shortlist that corrects for how harsh or generous each reader is. React and SCSS on the front, FastAPI and MongoDB behind it, and one recorded JSON contract that both sides test against.

![Home page with the spring window drawn as a tide gauge](docs/home.png)

| The reading desk | The editor's desk (dark) |
|---|---|
| ![A claimed manuscript beside the scoring rubric](docs/reading.png) | ![Calibrated shortlist and reader calibration chart](docs/desk-dark.png) |

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph web [web/: React 19 + Vite + SCSS]
      H[Home: tide gauge] --- S[Submit: 3-step form] --- T[Status: ref + token]
      R[Reading desk] --- D[Editor's desk]
    end
    web -- /api JSON --> A[FastAPI]
    A --> P[press.py<br/>windows, idempotent submit]
    A --> Q[reading.py<br/>leases, blind reads]
    A --> K[desk.py + calibration.py<br/>shortlist, kappa]
    P & Q & K --> M[(MongoDB<br/>windows · submissions · authors<br/>readers · idempotency · events)]
    C[[contract/examples.json]] -. recorded from .-> A
    C -. replayed by .-> web
```

The design decisions, the alternatives I rejected and the limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Front-End Engineer (full stack) · **Stack:** React 19, JavaScript, SCSS, Vite, Vitest + Testing Library, Playwright + axe · Python, FastAPI, Pydantic, PyMongo, MongoDB 8 (mongomock locally), pytest + Hypothesis

## 🧩 The problem

Small presses that read unagented manuscripts get hundreds in a few weeks, read by volunteers. Three things go wrong:

1. **Windows overfill.** A press says it will read 450 and gets 700, because the cap was checked and then written in two separate steps.
2. **Readers aren't interchangeable.** One reader's 12 out of 20 is another's 16. If the shortlist is a plain average, a book's chances depend on who happened to pick it up.
3. **Authors hear nothing.** They can't tell whether their pages have been read, are waiting for an editor, or are lost.

## ✨ Features

- **A tide gauge for the window.** The home page draws the open window as a tide coming in: the water rises as places are taken, and the window closes when the tide is in. The numbers sit next to it in text.
- **Three-step submission** with a numbered stepper. The step is in the address (`?step=pages`), so the back button and refresh work. The draft survives a reload in this tab. Live word counts use the same word rule as the API. Errors appear under each field and focus moves to the first one. Server refusals (already sent, window full) are shown as they come back.
- **A window can't overfill.** One conditional `find_one_and_update` both checks for a free place and takes it. A repeated `Idempotency-Key` replays the first answer instead of taking a second place. Sending the same book twice is refused.
- **Private status.** The author gets a reference and a token, shown once. The token is stored only as a hash. A wrong token and an unknown reference get the same reply, so a reference alone reveals nothing. The timeline shows what authors should see: readers' scores and tiebreaks stay internal.
- **Blind reading queue.** A reader claims the next manuscript with one atomic update, holding a 45-minute lease. Tiebreaks are claimed first. Readers never see the author's name: it lives in a separate collection that their queries never touch. A read only counts if the reader still holds the lease.
- **Tiebreaks.** Two reads five or more points apart get a third, and then the median decides.
- **Reader calibration.** Each reader's leniency is measured on manuscripts they shared with others, shrunk towards zero for readers with few shared reads, and removed before reads are combined. The editor's desk shows the calibrated and raw ranks side by side, with a chart and agreement figures.
- **Editor's desk:** filter chips and sort in the address, pagination, every read with its scores, and decisions that follow the workflow state machine and are written to an audit trail.
- **Accessible and responsive:** usable from 360 px wide, fully by keyboard, with visible focus, a light and a dark theme, and reduced motion respected. Axe runs on every page in both themes.

## 🚀 Quick start

```bash
make install          # venv with the API, npm ci for the site
make api              # in-memory API with seeded history on :8000
make web              # Vite on :5173, proxying /api
```

Demo credentials (invented data, in-memory only): reader `SALT-READ-TERN-4471`, editor `SALT-EDIT-0001`. To check a submission, use reference `AUTUMN-0012` with token `K7QP-M2XW`. To run against real MongoDB: `docker compose up`.

## 📊 Key insights

From `saltmarsh report`, on 788 seeded manuscripts read by eight readers, each with a hidden leniency planted by the generator:

```text
reader             reads shared  mean  planted raw est.  shrunk  |gap|      r
Priya Madgwick       160    155   9.7     -2.6    -2.96   -2.82   3.09   0.87
Hester Quayle        183    175  10.6     -1.3    -1.53   -1.47   2.16   0.84
Nell Achterberg      166    158  11.8     -0.4    -0.49   -0.47   1.78   0.82
Tobias Fenn          170    165  12.3     +0.3    -0.06   -0.06   1.78   0.84
Ruth Bellamy         174    169  12.2     +0.0    +0.25   +0.23   1.91   0.79
Sam Okonedo          164    154  13.0     +1.1    +0.87   +0.83   1.84   0.82
Felix Marram         176    169  14.1     +1.7    +1.49   +1.42   1.91   0.87
Owen Treharne        181    170  13.9     +2.4    +2.29   +2.18   2.56   0.84

First two reads, quadratic-weighted kappa: raw 0.669, calibrated 0.823
Decided manuscripts: 594, full manuscripts requested: 33
Top 33 by raw score caught 27; by calibrated score 29 (7 places change)

Shortlist now: 28 manuscripts with the editor; 6 of the top 50 move five or more places once readers are calibrated
```

- **Calibration finds the planted biases.** Estimated leniency tracks the truth for every reader, from −2.8 (Priya, planted −2.6) to +2.2 (Owen, planted +2.4). A test asserts every estimate is within 0.8 points.
- **Agreement improves a lot.** The quadratic-weighted kappa between the first two reads of each manuscript rises from 0.67 to 0.82 once each reader's lean is removed. Much of what looked like readers disagreeing about the books was readers scoring on different scales.
- **The shortlist gets slightly better, and honestly not by much.** Of the 33 books editors went on to request in full, the top 33 by raw score included 27; by calibrated score, 29. With two reads per book, random pairings already average out much of the bias. Calibration matters most at the margin, for a book that drew two harsh readers. On the live shortlist 6 of the top 50 move five or more places.

## 🏗 Project structure

```text
saltmarsh-press-submissions/
├── api/
│   ├── src/saltmarsh_submissions/
│   │   ├── app.py            # routes, auth dependencies, error envelope, request ids
│   │   ├── press.py          # windows, idempotent submission, status, withdrawal
│   │   ├── reading.py        # leases, blind reads, settling a manuscript
│   │   ├── desk.py           # calibrated shortlist, decisions, stats
│   │   ├── calibration.py    # leniency with shrinkage, weighted kappa
│   │   ├── rubric.py         # criteria, outcomes after each read
│   │   ├── workflow.py       # status state machine, what authors see
│   │   ├── db.py             # validators, indexes, versioned migrations
│   │   ├── seed.py           # eighteen months of invented history
│   │   └── cli.py            # serve, export-contract, report
│   └── tests/                # 38 tests + 5 that need a real MongoDB (run in CI)
├── web/
│   ├── src/pages/            # Home, Submit, Status, Read, Desk, SignIn, NotFound
│   ├── src/components/       # TideGauge, Stepper, Rubric, CalibrationChart, BookCover, bits/
│   ├── src/lib/              # word counting, tide geometry, formatting
│   ├── src/styles/           # tokens, base, layout, components, pages
│   ├── tests/                # 30 Vitest tests + the shared contract fake
│   └── e2e/                  # Playwright + axe, desktop and phone
├── contract/examples.json    # responses recorded from the real API
└── docs/                     # ARCHITECTURE.md, screenshots
```

## 🎯 Skills demonstrated

- **Product front end:** a real multi-page site with its own visual identity (tide gauge, book typography for the reading view, drawn covers), and forms that help rather than scold.
- **Accessibility as a test, not a hope:** axe on every page in light and dark, with keyboard flows, focus management on step changes, labelled radio groups for the rubric, and a text alternative for every chart.
- **State in the URL:** the form step, the desk filters, sort and page are all shareable and work with the back button.
- **A contract between front and back:** the API records its real responses, the API test fails if the recording is stale, and both the unit tests and the browser tests replay it.
- **MongoDB used properly:** conditional updates instead of read-then-write, `$jsonSchema` validators, compound indexes proven with `explain`, TTL expiry for idempotency keys, aggregation pipelines, and concurrency tests that run against a real server in CI.
- **Measurement over claims:** calibration is checked against planted truth and compared with the raw baseline, including where it barely helps.

## 🧪 Running tests

```bash
cd api && pytest -q                       # 38 tests; set MONGO_URL for the 5 real-server ones
cd api && ruff check . && ruff format --check .
cd web && npm run lint && npm test && npm run build
cd web && PW_CHANNEL=chrome npm run e2e   # 8 browser tests on desktop and phone
```

## 🙏 Credits

The number counter and section fade-ins are adapted from [React Bits](https://github.com/DavidHDev/react-bits) (MIT + Commons Clause, © David Haz). The split editorial hero, the numbered stepper and the filter chips were inspired by community components on [21st.dev](https://21st.dev) and hero layouts on [MotionSites](https://motionsites.ai), written from scratch in this project's SCSS. Fonts: Newsreader and Public Sans (SIL Open Font License).

## 📄 License

MIT. Saltmarsh Press, its books, readers and authors are invented. Nothing is sent anywhere beyond the demo's own API.
