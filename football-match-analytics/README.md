# ⚽ Football Match Event Analytics

A SQL-first analytics warehouse for the Calder Vale League, an invented 16-club English football league. A dbt project on DuckDB turns about 200,000 raw match events (passes, shots, tackles and fouls with pitch coordinates) into the answers club analysts ask every week: which teams are getting lucky, does the league table lie, did sacking the manager work, and which players stand out per 90 minutes. Everything, including the synthetic season itself, is written in SQL and checked by 72 dbt tests.

![Points vs expected points](docs/points_vs_expected.png)

## 🏛 Architecture

```mermaid
flowchart LR
    G[Generated in SQL<br/>fixtures, lineups,<br/>200k-event feed] --> S[Staging<br/>dedupe + versions]
    S --> I[Intermediate<br/>xG, possession chains,<br/>goal distributions, Elo]
    I --> M[Marts<br/>league & expected table,<br/>luck, form, managers,<br/>players, forecasts]
    M --> X[Weekly analysis pack<br/>dbt exposure]
```

The full lineage, the layer rules and the design trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Analyst · **Stack:** SQL (dbt-core 1.12 + DuckDB 2.0), recursive CTEs, window functions, ASOF joins, CUBE, QUALIFY, incremental models, dbt unit tests, SQLFluff

## 🧩 The problem

League tables reward results, but results are noisy: a club can win 1-0 from one shot while being dominated. Clubs want to know:

1. **Does the table lie?** How many points did each club *deserve* from the quality of chances it created and conceded?
2. **Who is finishing above their chances**, and is that skill or luck?
3. **Did changing manager work**, or did results just return to normal?
4. **Is there a home advantage**, and does it change by kick-off slot?
5. **Do short turnarounds** (midweek games) hurt performance?
6. **Which players stand out** per 90 minutes in their position?

## ✨ Features

- **Synthetic league generated in SQL:** circle-method double round robin, midweek rounds, postponements rearranged after the final round, rotation and substitutions, and a messy event feed (0.4% duplicate deliveries, 0.3% version-2 corrections, 0.5% missing coordinates).
- **Expected goals (xG)** from shot distance, angle, header and pressure, as a tested macro.
- **Possession chains** with gaps-and-islands (`lag` + running `sum`).
- **Expected points:** a recursive CTE folds every shot into a Poisson-binomial goal distribution per team per match, then combines both sides into win/draw/loss probabilities.
- **Elo ratings** updated match by match in a recursive CTE (all 16 ratings carried as a list), looked up with an **ASOF join** and scored with the **Brier score**.
- **Manager spells as a type 2 slowly changing dimension**, joined to matches with a range join.
- **Pressing metrics:** PPDA and field tilt per team per match.
- **League table with tie-breakers**, position after every round, unbeaten and winless **streaks** (gaps-and-islands), home advantage by **CUBE**, rest-day effects with **95% confidence intervals**, player per-90 rankings with **QUALIFY**.
- **Incremental event fact** (`delete+insert` on `event_id`, watermark on `ingested_at`).
- **72 tests:** generic, 8 unit tests and 13 cross-model reconciliation tests.

## 🚀 Quick start

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/dbt build --profiles-dir .          # generates the season, builds 34 models, runs 72 tests
.venv/bin/sqlfluff lint models tests           # zero violations
duckdb target/warehouse.duckdb -c "select * from marts.mart_league_table"
```

`make build`, `make lint` and `make charts` wrap the same commands. The charts script needs `duckdb` and `matplotlib`.

## 📊 Key insights

All numbers come from querying the built marts (`dbt build` takes about 2 seconds on a laptop: 200,536 raw event rows cleaned to 199,050 events, 44,721 possession chains and 5,669 shots).

### 1. The table vs the expected table (`mart_league_table`)

| Pos | Club | P | W | D | L | GF | GA | Pts | xG | xGA | xPts | Pts − xPts | xPts rank |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | Ravensworth United | 30 | 20 | 4 | 6 | 56 | 25 | 64 | 44.6 | 29.7 | 51.5 | 12.5 | 3 |
| 2 | Calder Athletic | 30 | 16 | 7 | 7 | 55 | 36 | 55 | 46.4 | 32.8 | 50.6 | 4.4 | 4 |
| 3 | Ashworth Rovers | 30 | 17 | 3 | 10 | 55 | 32 | 54 | 54.1 | 29.5 | 56.9 | -2.9 | 1 |
| 4 | Brindley Town | 30 | 16 | 6 | 8 | 54 | 38 | 54 | 51.9 | 37.1 | 51.6 | 2.4 | 2 |
| 5 | Dunmore United | 30 | 14 | 4 | 12 | 40 | 39 | 46 | 34.2 | 34.4 | 41.1 | 4.9 | 9 |
| 6 | Garrowby FC | 30 | 13 | 7 | 10 | 34 | 38 | 46 | 30.3 | 39.7 | 34.5 | 11.5 | 12 |
| 7 | Kestle Borough | 30 | 12 | 8 | 10 | 44 | 37 | 44 | 39.2 | 37.8 | 41.9 | 2.1 | 7 |
| 8 | Holloway Park | 30 | 13 | 4 | 13 | 44 | 41 | 43 | 37.0 | 42.2 | 37.8 | 5.2 | 10 |
| 9 | Netherby Villa | 30 | 12 | 5 | 13 | 43 | 39 | 41 | 45.0 | 35.9 | 46.9 | -5.9 | 5 |
| 10 | Elmswick City | 30 | 11 | 8 | 11 | 37 | 37 | 41 | 45.4 | 35.9 | 46.7 | -5.7 | 6 |
| 11 | Pelham Forest | 30 | 10 | 5 | 15 | 35 | 46 | 35 | 33.9 | 43.3 | 34.4 | 0.6 | 13 |
| 12 | Fernley Albion | 30 | 9 | 7 | 14 | 30 | 39 | 34 | 32.5 | 43.4 | 32.9 | 1.1 | 14 |
| 13 | Lynfield Rangers | 30 | 9 | 7 | 14 | 41 | 53 | 34 | 40.1 | 41.3 | 41.9 | -7.9 | 7 |
| 14 | Otterburn Athletic | 30 | 9 | 6 | 15 | 37 | 45 | 33 | 32.3 | 49.4 | 29.8 | 3.2 | 15 |
| 15 | Ingleby Wanderers | 30 | 6 | 7 | 17 | 32 | 66 | 25 | 29.5 | 53.7 | 25.8 | -0.8 | 16 |
| 16 | Marchbank Town | 30 | 6 | 6 | 18 | 37 | 63 | 24 | 38.2 | 48.5 | 35.3 | -11.3 | 11 |

- **Ravensworth United won the league by 9 points but were only the third-best side on chance quality.** They took 64 points from 51.5 expected, 12.5 more than their chances were worth, mostly by scoring 56 goals from 44.6 xG.
- **Ashworth Rovers created the best chances in the league** (54.1 xG, 29.5 xGA, 56.9 expected points) but finished third. On this evidence they were the strongest team.
- **Marchbank Town were relegated with 24 points but deserved 35.3** (expected 11th). Their problem was conceding: 63 goals against 48.5 xGA.
- Garrowby FC (+11.5) is the club most likely to fall next season if its luck evens out.

### 2. Skill or luck? (`mart_finishing_luck`)

Under the xG model each shot is a Bernoulli trial, so goals minus xG can be turned into a z-score.

- Only **1 of 16 clubs** finished significantly above its chances at the 5% level: Ravensworth (+11.4 goals, z = 2.10).
- **3 of 98 players with 20+ shots** are flagged as significant, fewer than the 4.9 you would expect by pure chance at that level. Only Ben Atherton (Otterburn Athletic, 13 goals from 5.57 xG, z = 3.53) stands out after allowing for multiple comparisons.
- **Validation against the hidden ground truth:** the generator gives each club a secret finishing skill. The correlation between a club's z-score and its true skill is only **0.19**. One season of shots is not enough to separate finishing skill from luck, which is exactly why recruitment should look at xG rather than goals.

### 3. Did changing manager work? (`mart_manager_change`, 8 matches either side)

| Club | New manager | Points/game before → after | xG difference/game before → after |
|---|---|---|---|
| Otterburn Athletic | Imran Chaudhry | 0.25 → 1.25 | -0.90 → -0.20 |
| Pelham Forest | Callum Dewhurst | 0.75 → 1.13 | +0.34 → -0.54 |
| Marchbank Town | Lena Haugland | 0.75 → 0.00 | -0.24 → -0.45 |

Two of three clubs collected more points after the change, but **only Otterburn also improved its chance quality**. Pelham's points rose while its xG difference fell by 0.88 a game: the old manager was sacked after an unlucky run (0.75 points a game against 1.55 expected) and results simply caught up. The generator contains no manager effect at all, so this is the classic regression-to-the-mean trap the analysis is designed to expose.

![League position by round](docs/position_by_round.png)

### 4. Home advantage (`mart_home_advantage`, CUBE over venue and kick-off slot)

| Venue | Team-matches | Points/game | Goals/game | xG/game | Win rate |
|---|---:|---:|---:|---:|---:|
| Home | 240 | 1.633 | 1.596 | 1.470 | 47.9% |
| Away | 240 | 1.171 | 1.212 | 1.174 | 32.5% |

Home sides earned **0.46 more points a game** and created 0.30 more xG. The xG gap explains most of the goal gap (0.38), so the advantage shows up in chance creation, not just finishing.

### 5. Rest days (`mart_rest_days`)

| Rest before match | Matches | Points/game | Mean xG difference | 95% CI |
|---|---:|---:|---:|---|
| 2-4 days | 122 | 1.42 | +0.023 | -0.175 to +0.222 |
| 7-8 days | 320 | 1.41 | -0.003 | -0.126 to +0.121 |
| 9+ days | 22 | 1.36 | -0.113 | -0.423 to +0.198 |

**No detectable effect:** every interval includes zero. That is the correct answer here (the generator has no fatigue), and the intervals show how wide the uncertainty is with one season of data. Any claim of a midweek effect would need several seasons.

### 6. Pressing and forecasting

- Lower PPDA (more intense pressing) goes with higher field tilt (correlation -0.38) and better xG difference (-0.27).
- Elo forecasts from October onwards score a Brier score of **0.600** against **0.620** for league base rates: a modest **3.3% skill score**. Ratings carry real information, but one season of 240 matches limits how much.

## 🏗 Project structure

```
football-match-analytics/
├── dbt_project.yml, profiles.yml, requirements.txt, .sqlfluff
├── seeds/                   clubs (with hidden generator ratings), manager appointments
├── macros/                  uniform()/rand_int() generators, xG, shot geometry, points
├── models/
│   ├── generated/           fixtures, players, lineups, possessions, event feed (all SQL)
│   ├── staging/             typed, de-duplicated sources (+ unit test)
│   ├── intermediate/        shots, possession chains, team stats, goal distributions, Elo
│   └── marts/               facts, dimensions (SCD2), 10 analysis marts, exposure
├── tests/                   13 singular reconciliation tests
├── scripts/make_charts.py   README charts from the built marts
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Advanced analytical SQL:** recursive CTEs (probability distributions, sequential ratings), gaps-and-islands, running totals and per-round ranking, ASOF and range joins, CUBE with `grouping()`, QUALIFY, `percent_rank`.
- **Statistics in SQL:** Poisson-binomial expected points, z-scores against a Bernoulli model, confidence intervals, Brier skill score, and honest handling of multiple comparisons.
- **Analytics engineering:** layered dbt project, incremental model with a watermark, type 2 dimension, exposures, documented columns, SQLFluff-clean code.
- **Data quality:** duplicates, late corrections and missing values handled explicitly and covered by reconciliation tests.
- **Communicating findings:** each insight is quantified, tied to a decision (recruitment, manager changes, scheduling), and states when the data cannot support a conclusion.

## 🧪 Running tests

```bash
.venv/bin/dbt build --profiles-dir .
```

`dbt build` runs every model and all 72 tests: 51 generic tests, 8 unit tests and 13 singular tests. CI also runs `sqlfluff lint models tests`.

## 📄 License

MIT. See [LICENSE](LICENSE). The Calder Vale League, its clubs, players and managers are invented.
