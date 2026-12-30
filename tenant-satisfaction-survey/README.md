# 🏘 Did Tenant Satisfaction Really Fall?

A social landlord's satisfaction score drops from **71% to 63%** in a year. The board is about to change its repairs contractor. But the landlord also stopped phoning tenants and started sending an online form. This analysis works out how much of the fall is real, which neighbourhoods can fairly be called the worst, and what would help.

**The answer: about 6 of the 8 points came from the change of method. The real change is best put at −1.9 points, and could be zero.** The landlord, Calderwick Homes, is made up, so the true figure is known: −2.0.

![Change in satisfaction by three methods: as reported, weighted, and as if everyone had been phoned](reports/1_headline.png)

The full write-up is in **[reports/FINDINGS.md](reports/FINDINGS.md)**.

## 🏛 Architecture

```mermaid
flowchart LR
    W[world.py<br/>14,800 homes, truth known] --> M[messy.py<br/>files with planted faults]
    M --> C[clean.py<br/>one answer per home, a log that adds up]
    C --> R[weights.py<br/>raking]
    C --> H[model.py<br/>multilevel model]
    R & H --> A[change.py<br/>how much is real?]
    H --> P[places.py<br/>league table with doubt]
    H --> D[drivers.py<br/>repairs]
    A & P & D --> F[FINDINGS.md + charts]
    W -. "400 worlds" .-> S[study.py<br/>does the method work?]
    S --> F
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Analyst · **Stack:** Python, pandas, NumPy, matplotlib, pytest, Hypothesis

## 🧩 The problem

Since 2023 every social landlord in England has had to publish Tenant Satisfaction Measures. The regulator's [survey requirements](https://www.gov.uk/government/publications/tenant-satisfaction-measures-tenant-survey-requirements) let landlords choose how to ask, and say that a change of method from one year to the next must be explained. That matters, because people are kinder to a person on the phone than to a form.

Weighting is the usual fix for surveys. It cannot fix this, because it corrects *who* answered and not *how* they were asked. The way out is in the data: in the first quarter, tenants were split at random between a call and a form.

## ✨ Features

* **Cleaning that adds up.** 6,842 rows in, 6,558 used, every dropped row given a reason. It handles two date layouts, second answers from the same household, replies sent twice, people not on the register, and April replies to March invitations.
* **Raking weights** on six margins, with a cap so that no one person speaks for a street.
* **A multilevel logistic model written in NumPy**, so neighbourhoods with few replies are not judged on luck.
* **Post-stratification:** predicts every home on the register as if it had been phoned, with the uncertainty carried through.
* **A league table that admits doubt:** the chance that each place is really in the bottom three.
* **The regulator's sample-size rule**, tested against its published table.
* **A test of the method itself** in 400 made-up worlds.

## 🚀 Quick start

```bash
cd tenant-satisfaction-survey
pip install -e ".[dev]"

tenant-survey generate      # writes the landlord's messy files to data/
tenant-survey analyse       # cleans, analyses, draws the charts, writes reports/FINDINGS.md
tenant-survey sample-size --homes 14800
tenant-survey study         # 400 worlds, about 90 seconds on 8 cores
```

## 📊 Key insights

```text
As reported        -8.1 points (-10.5 to -5.6)
Weighted           -7.8 points (-10.4 to -5.2)
As if all by phone -1.9 points (-4.7 to +1.0)
Random trial       -14.2 points (-18.6 to -9.9) for online against phone
True change        -2.0 points
```

1. **Do not call it a collapse, and do not change contractor because of it.** Report the figure, explain the change of method, and show the adjusted figure beside it.
2. **Clear repairs that are open past their target.** Tenants with one are 38% satisfied, against 72% where repairs were on time. Clearing 895 of them goes with +2.1 points overall, 2.2 times as much per home as fixing late finishes.
3. **Name one neighbourhood, not three.** Bankfoot is almost certainly in the bottom three. Four others might be.
4. **Keep a small random split every year,** or next year's figure will have the same problem.

![Where the fall came from, step by step](reports/2_where_the_fall_came_from.png)

![Neighbourhoods with intervals](reports/5_neighbourhoods.png)

**Does the method work, or was it lucky?** In 400 made-up worlds, half of them with no change at all:

| Method | Average error | Interval holds the truth | Says "fall" when nothing changed |
|---|---|---|---|
| As reported | −6.7 points | 0% | 100% |
| Weighted only | −6.7 points | 0% | 100% |
| Weighted, and as if by phone | 0.0 points | 97% | 4% |

**Where the model did not win:** it is hardly better than a simple average at picking the three worst neighbourhoods (2.25 right against 2.21). What it adds is an honest range.

These worlds have the same shape as the model, so they are a fair test of the arithmetic and a kind one of the assumptions.

## 🏗 Project structure

```text
src/tenant_satisfaction_survey/
  world.py messy.py      the made-up landlord and its files
  clean.py               files to one valid answer per home per year
  weights.py planning.py raking, intervals, sample sizes
  model.py change.py     the model, and the main question
  places.py drivers.py   neighbourhoods and repairs
  study.py               repeated worlds
  charts.py report.py cli.py
reports/                 findings, eight charts, study results
tests/                   52 tests
```

## 🎯 Skills demonstrated

* Asking whether a number changed because the world did or because the measuring did
* Survey statistics: weighting, design effects, randomised comparison, multilevel modelling
* Showing uncertainty in a way a board can act on
* Testing a method against known truth, and reporting where it does not help
* Findings generated from the run, so the words and the numbers cannot drift apart

## 🧪 Running tests

```bash
ruff check . && ruff format --check .
pytest -q
```

## 📄 License

MIT
