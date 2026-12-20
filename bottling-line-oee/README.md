# 🍾 Bottling Line OEE

A dbt project that answers a factory manager's daily question: **our bottling lines make 73% of what they could, so where does the other 27% go?** It takes three raw feeds from a fictional drinks plant (stop messages, minute counters, fill checks), repairs them, and splits every second of planned time on six lines into good output or one of nine losses, with the cost in pounds. All logic, including the 13 weeks of generated data, is SQL. The result is a one-page dashboard that opens without a server.

![Dashboard for the whole site](docs/dashboard-site.png)

Download [docs/dashboard.html](docs/dashboard.html) and open it in a browser to use the filters.

## 🏛 Architecture

```mermaid
flowchart LR
    A[Stop messages<br/>repeats, recoding, gaps] --> I[State intervals<br/>clipped to shifts]
    B[16-bit counters<br/>wrap, restart, late] --> M[Output per minute<br/>incremental]
    R[Ideal rates<br/>SCD2] --> S
    I & M --> S[fct_shift_oee<br/>seconds that add up]
    S --> L[Loss tree] & T[Standard change] & W[Speed trend]
    I --> P[Pareto, MTBF,<br/>changeover matrix]
    F[Fill checks] --> C[Control chart,<br/>episodes]
    L & T & P & C --> D[Dashboard]
```

Model graph, decisions and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** BI Developer · **Stack:** SQL, dbt, DuckDB, SQLFluff, HTML + SVG dashboard

## 🧩 The problem

OEE (overall equipment effectiveness) is the number factories are run by. It is also easy to get wrong:

* Short stops are never logged, so the stop report blames breakdowns for everything.
* The counter goes back to zero by itself, twice a shift or more.
* Somebody averages percentages.
* A line's target is lowered, its OEE goes up, and the team gets the credit.

This project measures each of those instead of ignoring it.

## 📊 Key insights

13 weeks, 1,404 shifts, 249.9 million units.

| Line | OEE | Availability | Performance | Quality | Largest loss |
|---|---|---|---|---|---|
| Site | 73.0% | 84.7% | 87.5% | 98.5% | Slow running, 9.8 points |
| 1 Glass | 76.4% | 86.9% | 88.8% | 99.0% | Slow running, 9.1 |
| 2 Glass | 72.0% | 82.8% | 88.0% | 98.9% | Slow running, 9.5, then changeovers, 9.0 |
| 3 Glass | 73.6% | 86.3% | 86.3% | 98.9% | Slow running, 11.1 |
| 4 PET | 70.7% | 84.1% | 85.1% | 98.8% | Slow running, 12.0 |
| 5 PET | 69.3% | 80.1% | 87.4% | 99.0% | Logged short stops, 11.4 |
| 6 Cans | 74.5% | 86.9% | 89.1% | 96.2% | Slow running, 8.8 |

1. **The largest loss is on no stop report.** Slow running costs 9.8 points of OEE, almost twice as much as changeovers (5.2) and nearly three times as much as breakdowns (3.6).
2. **Three quarters of line 3's "improvement" is an easier target.** Its ideal rates were lowered on 12 October. Reported OEE rose by 9.4 points in four weeks; at the old rates it rose by 2.4. The other 7.0 points are the new standard.
3. **Line 4 is wearing out.** Its running speed falls by 1.1 points of the ideal rate every week (R² 0.996; the other lines are flat), and its conveyor causes 69 of its 103 breakdown hours. Its MTBF is 11.6 running hours; the other lines manage 21 to 26.
4. **Line 5 has a jam problem, not a breakdown problem.** Short stops, logged and unlogged, cost about £507,000 of contribution in 13 weeks. Breakdowns cost £111,000.
5. **Line 2 takes twice as long to change over.** The median is 80 minutes, against 40 to 46 elsewhere. Getting it to 44 would free about 82 hours and £183,000 of contribution a quarter, if the extra output can be sold.
6. **Direction matters in a changeover plan.** The best round trip through the four bottle sizes takes 206 minutes and the worst 231.
7. **Line 1's filler drifted low for three days.** From 20 to 22 October the fill fell a little more each day, to 2.0 ml below normal on the last one. The control chart signalled on the first morning.

![Line 1 in October, with the fill drift](docs/dashboard-line-1.png)

These patterns were planted in the generated data, and the point is that the models find them from damaged feeds. The money figures show the method, not a real plant.

## ✨ Features

* **Nine losses that add up to planned time**, to the millisecond, for every shift
* **Counter repair**: wrap-round and PLC restarts told apart, lost, repeated and late readings handled. Derived output equals the generated truth: 249,869,696 units
* **Micro-stop detection** by comparing the stop log with the counter. It finds about 89% of the stop time that nobody logged
* **Ideal rates as an SCD2 dimension**, and a mart that separates real change from a changed target
* **Shift calendar in UK time**, including the nine-hour night when the clocks go back
* **Gaps and islands** for stops across handovers and for control chart episodes
* **Fill control chart** (X-bar and R, frozen limits, four Western Electric rules) in window functions
* **Changeover matrix and best sequence** with a recursive CTE
* **Metric macros**, so that OEE is defined in one place and always as a ratio of sums
* **Incremental loading** with a late-arrival window, proven equal to a full rebuild
* **Dashboard** with filters in the address, tables behind every chart, light and dark

## 🚀 Quick start

```bash
make install     # Python 3.13 virtual environment with dbt, DuckDB and SQLFluff
make build       # generates the data, builds 30 models, runs all tests (a few seconds)
make dashboard   # writes docs/dashboard.html
```

## 📟 Example output

```text
$ make build
Finished running 1 exposure, 1 incremental model, 5 seeds, 24 table models, 50 data tests, 9 unit tests, 5 view models
Done. PASS=94 WARN=0 ERROR=0 SKIP=0 NO-OP=1 REUSED=0 TOTAL=95

$ make incremental
day by day:   482031 183578249 2851458 5708471127010867696
all at once:  482031 183578249 2851458 5708471127010867696
identical
```

`select * from marts.mart_standard_change`:

| line | changed on | reported before | reported after | at old rates, before | at old rates, after | reported change | real change |
|---|---|---|---|---|---|---|---|
| 3 | 2026-10-12 | 0.688 | 0.782 | 0.688 | 0.712 | +0.094 | +0.024 |

Raw volumes: 674,100 simulated minutes, 674,651 counter readings, 22,000 stop messages, 87,820 weighed bottles. The whole build takes about two seconds on a laptop.

## 🏗 Project structure

```text
seeds/                 lines, products, shift patterns, stop reasons, ideal rate history
macros/                OEE formulas, UK time, repeatable random numbers
models/generated/      the synthetic plant and its imperfect feeds
models/staging/        one clean model per feed
models/intermediate/   intervals, output per minute, rate in force, running minutes
models/marts/          facts, dimensions, KPI marts
tests/                 12 reconciliation and accuracy tests
scripts/               dashboard builder, incremental check
docs/                  architecture, dashboard, screenshots
```

## 🎯 Skills demonstrated

* Dimensional modelling with clear grains, SCD2 and additive facts
* KPI definitions that hold at every level, and spotting when a KPI is being flattered
* Advanced SQL: window frames, range and ASOF joins, gaps and islands, recursive CTEs, `CUBE`/`ROLLUP`, `UNPIVOT`
* Data quality work on machine data, with accuracy measured against a known truth
* dbt practice: layers, unit tests, incremental models, exposures, documentation, CI
* Accessible dashboard design and findings written for managers

## 🧪 Running tests

```bash
make build   # 59 tests: 38 schema, 12 reconciliation and accuracy, 9 unit
make lint    # SQLFluff
```

## 📄 License

MIT. See [LICENSE](LICENSE).
