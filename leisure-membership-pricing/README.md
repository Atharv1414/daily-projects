# 🏊 Leisure Centre Membership Pricing Review

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-013243?logo=numpy&logoColor=white)
![matplotlib](https://img.shields.io/badge/matplotlib-charts-11557c)

## 🧩 Business problem

Corvane Leisure Trust, an invented charity, runs six council leisure centres. It has to find **£140k** more
membership income next year. The Head of Operations thinks last summer's £3 price pilot drove members away,
and one gym is over capacity on an average weekday evening. This review works out what the pilot really did, using
difference in differences with a placebo test. It measures crowding hour by hour from turnstile data, and
projects five pricing options over 12 months against three criteria agreed in advance: close the gap, keep every gym under 95% of
capacity, and protect concession members. No option passes all three, and the paper says so instead of
recommending the nearest miss. It shows which option comes closest, what it misses, and how sure that is.

**Role focus:** Business Analyst · **Stack:** Python, pandas, NumPy, matplotlib, pytest · difference in
differences, parametric bootstrap, price elasticity, capacity analysis, options appraisal, sensitivity
(tornado + break-even), BRD with Gherkin acceptance criteria

## 🎯 Skills demonstrated

- **Stakeholder requirements:** a [BRD](docs/BRD.md) with objectives, a stakeholder map, user stories,
  Gherkin acceptance criteria and post-launch KPIs with owners.
- **Challenging an anecdote with evidence:** "the pilot drove members away" is tested properly. Half of the
  apparent effect turns out to be a competitor opening.
- **Sound evaluation:** difference in differences against control centres, a bootstrap interval and a placebo test.
- **Pricing analysis:** the pilot is turned into churn, joiner and trade-down elasticities that cost any option the same way.
- **Options appraisal against agreed criteria,** including "do nothing", with a recommendation by rule that can be "none of these".
- **Honest uncertainty:** every criterion re-tested at both ends of each assumption, a tornado, a break-even elasticity, and a [recommendations paper](docs/RECOMMENDATIONS.md) for the board.

## ✨ Features

- **A realistic, messy CRM export:** one row per membership spell, with duplicates, test accounts, spelling
  variants and swapped dates. Every cleaning rule is logged.
- **Pilot evaluation that a sceptic would accept:** a ratio of ratios, which removes the budget gym that opened
  two months after the pilot, plus a fake-date placebo.
- **Crowding from the member mix:** visit rates by centre, tier and hour, so a price that moves people to
  Off-Peak shows up in the evening peak.
- **Five options, one model:** each centre projects from its own last 12 months at today's prices.
- **Checked against a planted truth:** the generator knows the real pilot effects. The analysis never sees them,
  and the tests check they fall inside its intervals.
- **Generated paper:** `pricing-review build` rewrites `docs/RECOMMENDATIONS.md` and five charts from the model,
  so the numbers in the document can't drift.

## 🏛 Architecture

```mermaid
flowchart LR
    G[datagen.py<br/>CRM spells, price list,<br/>turnstile swipes] --> C[cleaning.py<br/>logged rules]
    C --> P[panel.py<br/>monthly members,<br/>joiners, leavers, moves]
    P --> D[pilot.py<br/>diff in diffs,<br/>bootstrap, placebo]
    G --> K[capacity.py<br/>utilisation by hour]
    P & D & K --> S[scenarios.py<br/>5 options x 12 months,<br/>criteria, tornado]
    S --> R[report.py + charts.py<br/>RECOMMENDATIONS.md]
```

Design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Columns and KPI formulas
are in [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md).

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/leisure-membership-pricing && pip install -e .
pricing-review summary     # headline numbers, about 2 seconds
pricing-review build       # regenerates docs/RECOMMENDATIONS.md and docs/charts/
```

## 📊 Example output

Output of `pricing-review summary`:

```text
28,377 CRM rows in, 28,148 spells after cleaning, 14,554 members projected a year from now if prices are held

Standard price pilot (£36 -> £39 at 3 of 6 centres, July 2025)
  churn: +14% (95% CI +4% to +26%); a before-and-after alone says +25%
  placebo test on a fake start date: +3% (CI -9% to +17%)
  joiners: -6% (CI -15% to +4%); moves to Off-Peak: +0.54% of Standard members a month
  price elasticity of churn 1.7, of joiners -0.7

Busiest gym: Stanbury Cross at 105% of capacity at 18:00 on weekdays (limit 95%)

option                                   extra income   peak  concessions  verdict
A. Hold prices                                    £0k 106.2%          +0%  fails gap, crowding
B. Standard £39 everywhere                       £50k 100.4%          +0%  fails gap, crowding
C. Everything +5%                               £168k 101.5%          -3%  fails crowding, concessions
D. Everything +5%, Concession frozen            £147k 102.0%          +0%  fails crowding
E. D + Standard £41 at Stanbury Cross           £164k  96.5%          +0%  fails crowding

No option meets every criterion, so none is recommended. E comes closest: it fails crowding.
```

![Extra income by option](docs/charts/options.png)

| | |
|---|---|
| ![Pilot against other centres](docs/charts/pilot.png) | ![Gym use by hour](docs/charts/peaks.png) |
| ![Stanbury Cross before and after](docs/charts/stanbury.png) | ![Sensitivity](docs/charts/tornado.png) |

## 💡 Key insights

- **The pilot raised Standard churn by 14% (95% CI +4% to +26%), not 25%.** A before-and-after at the pilot
  centres says +25%, but churn rose at the centres that kept £36 too, after a budget gym opened. The placebo
  test on a fake start date finds +3%, with an interval that includes zero.
- **Members trade down before they leave.** An extra 0.54% of Standard members a month moved to Off-Peak at
  the pilot centres. That keeps them paying and keeps them out of the evening peak.
- **Crowding is one centre's problem.** Stanbury Cross reaches 105% of capacity at 18:00 on weekdays. No
  other gym goes above 88%, so the answer can be local.
- **No option passes, and the paper says so.** "Everything +5%" (C) brings in the most, £168k, but loses 3% of
  concession members and leaves Stanbury Cross over capacity. Freezing Concession (D) fixes only the first.
  Adding Standard at £41 there (E) comes closest: **£164k**, with the peak down to **96.5%** against a 95% limit.
- **Income and crowding pull against each other.** If members barely react to price, the gap closes but the gym
  stays full. If they react strongly, the gym empties but income falls short. E fails at least one criterion in
  all eight sensitivity cases.
- **Raising prices still beats holding them.** E earns less than holding only if the price elasticity of churn
  reaches 4.9. The pilot's estimate is 1.7, with an upper bound of 3.1. The gain ranges from £91k to £238k.

## 🛠 Usage

| Command | What it does |
|---|---|
| `pricing-review summary` | Prints the pilot, crowding and options results |
| `pricing-review build [--docs DIR]` | Writes `RECOMMENDATIONS.md` and five charts |
| `pricing-review sample [--out DIR] [--rows N]` | Writes small sample extracts (as in `data/`) |
| `pricing-review export [--out DIR]` | Writes the full synthetic extracts as CSV |
| `python -m leisure_membership_pricing ...` | Same, without the console script |

All assumptions, including the decision criteria and the five options, are named constants in
`src/leisure_membership_pricing/config.py`.

## 🏗 Project structure

```text
leisure-membership-pricing/
├── src/leisure_membership_pricing/
│   ├── config.py      # centres, prices, criteria, options; planted truth for the generator
│   ├── datagen.py     # seeded CRM spells, price list, turnstile swipes, export faults
│   ├── cleaning.py    # rules with a log
│   ├── panel.py       # monthly members, joiners, leavers, tier changes; prices in force
│   ├── pilot.py       # difference in differences, bootstrap, placebo, elasticities
│   ├── capacity.py    # visit rates and utilisation by hour
│   ├── scenarios.py   # baseline, 12-month projection, criteria, tornado, break-even
│   ├── charts.py, report.py
│   ├── pipeline.py    # runs everything once
│   └── cli.py, __main__.py
├── tests/             # 41 tests, 99% coverage
├── data/              # sample extracts: 400 raw CRM rows, price list, swipes
└── docs/              # BRD.md, RECOMMENDATIONS.md, ARCHITECTURE.md, DATA_DICTIONARY.md, charts/
```

## 🧪 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q --cov=leisure_membership_pricing     # 41 tests
```

The tests cover each cleaning rule on hand-built rows, panel counts on a worked example, the estimators on
hand-made totals, recovery of the planted pilot effects, the placebo, crowding arithmetic, option prices
(including rounding to 50p), the criteria and recommendation rule, the break-even point, and the CLI.

## 📄 License

MIT. See [LICENSE](LICENSE). Corvane Leisure Trust, its centres, members, prices and all data are invented.
Effects of price on churn are illustrative and set in `config.py`.
