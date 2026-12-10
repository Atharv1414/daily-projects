# 🏦 IFRS 9 Credit Risk BI

Why did the bank's bad-debt allowance go up by a third this year? This project answers that for Pennard Group, an invented UK bank with three brands and £1.1bn of loans. It turns 871,000 untidy month-end ledger rows into a DuckDB warehouse that stages every loan, measures expected losses under four economic scenarios, and splits each month's change into nine causes **with nothing left over**. On top sit a metrics layer, row-level security, twelve controls and an interactive dashboard that works offline.

![Overview](docs/overview.png)

**Role focus:** BI Developer · **Stack:** SQL (DuckDB macros, list lambdas, window functions, full outer and range joins, `QUALIFY`), Python, pandas, NumPy, hand-written SVG dashboard in JavaScript, pytest + Hypothesis

**Open the dashboard:** download [reports/cro.html](reports/cro.html) and open it in a browser.

## 🏛 Architecture

```mermaid
flowchart LR
    R[Ledger, accounts, model,<br/>scenarios, general ledger] --> S[Staging<br/>+ quarantine]
    S --> F[Account-month snapshot<br/>stage and expected loss]
    F --> M[Movement<br/>nine drivers per account]
    F & M --> K[Marts]
    K --> L[Semantic layer<br/>+ row-level security]
    K --> D[Dashboard per user]
    K --> C[12 controls, incl. an<br/>independent NumPy calculation]
```

Design decisions, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 🧩 The problem

Since 2018 banks must hold an allowance for losses they *expect*, not only for loans that have failed. The figure depends on arrears, risk scores, models, economic forecasts and management judgement, all changing at once. Finance, risk and auditors each need to know what moved it, trust that it ties to the ledger, and see only their own part of the bank.

## 📊 Key insights

All figures are output of this project on its synthetic bank, December 2025 to November 2026 unless stated.

![What moved the allowance](docs/movement.png)

1. **The allowance rose from £11.6m to £15.4m, and customers are the main reason.** Worse risk grades added £3.6m and stage transfers £1.9m. The economic outlook added only £0.5m on balance: £2.0m went in by June and £1.6m came out in September.
2. **The first PD model was too low for four of five products.** It expected 177 card defaults in the year to November 2025; there were 242. The second version (October 2025) is in line for four of five, and still a little low for cards (380 expected, 424 actual).
3. **The overlay did its job.** Management had added £0.6m for the known weakness before the new model arrived. The model then added £0.9m and the overlay was removed, so most of the change was already paid for.
4. **Tidewell's newer unsecured lending is going bad faster.** Of cards and loans made in 2025, 3.6% had defaulted within twelve months, against 2.2% of those made in 2024. Pennard's own brand went from 2.1% to 2.7% in the same economy.
5. **Mortgages are 86% of loans but 41% of the allowance.** Cards are 2.5% of loans and 19% of the allowance.

| Did the model predict the defaults? | Is new lending getting riskier? |
|---|---|
| ![Model check](docs/model-check.png) | ![Vintage curves](docs/lending-quality.png) |

**What I would recommend:** recalibrate the card model again before year end, review Tidewell's acceptance rules from mid 2025, and report the overlay next to the model in every pack, since each explains the other.

## ✨ Features

- **Untidy sources handled openly:** re-sent files, corrected balances, blank fields and test accounts. Every raw row is kept, replaced or refused, and the three add up.
- **IFRS 9 staging in SQL:** 30 and 90-day backstops, relative and absolute PD tests, three-month probation with a window function.
- **One formula:** expected loss is a SQL macro used by both the balance sheet and the movement analysis.
- **Movement without a balancing figure:** new lending, repayment, balances, stages, grades, model, economy, overlays and write-offs, per account.
- **Versioned models and scenarios** as validity intervals.
- **Migration matrix, vintage curves and model calibration** with intervals.
- **Semantic layer:** 11 metrics with one definition each. It knows that balances do not add up over months and refuses questions that make no sense.
- **Row-level security:** each user's file contains only their rows.
- **Dashboard:** six tabs, filters for brand, product and period kept in the address, tooltips, tables beside the charts, light and dark, no libraries and no network.

## 🚀 Quick start

```bash
make install
make check        # builds everything in memory and runs the controls, about 4 seconds
make dashboard    # writes reports/<user>.html
.venv/bin/ifrs9 metrics coverage stage3_share --by brand product --as md.tidewell
```

## 📟 Example output

`ifrs9 check`:

```text
PASS  Every ledger row is kept, replaced or refused: 871,373 = 863,435 kept + 7,898 replaced + 40 refused
PASS  One row per account and month: 0 duplicates
PASS  No clean row is lost between staging and the snapshot: 0 missing rows
PASS  Allowance is between zero and the exposure: 0 rows outside
PASS  Accounts 90 days late are in stage 3: 0 exceptions
PASS  Accounts 30 days late are not in stage 1: 0 exceptions
PASS  Accounts that leave have a reason: 0 unexplained exits
PASS  Scenario weights add up to one: worst gap 1.1e-16
PASS  Drivers explain each account's movement: worst gap £0.000000000
PASS  Opening and closing tie to the balance sheet: £0.000000
PASS  Loans agree with the general ledger: largest unexplained £0.00; 1 documented difference
PASS  An independent NumPy calculation agrees: 120,086 account-months, 0 stage differences, worst £0.0000000
```

`ifrs9 metrics balance allowance coverage impairment_charge cost_of_risk --by brand --from 2025-12-01`:

```text
brand      balance  allowance coverage impairment_charge cost_of_risk
  COR  £89,157,091 £4,252,502    4.77%        £3,362,077      371 bps
  PEN £983,970,194 £8,300,428    0.84%        £7,138,924       76 bps
  TID  £42,666,273 £2,882,009    6.75%        £1,927,337      448 bps
```

The six SQL steps take about 1.4 seconds on an Apple M2.

## 🏗 Project structure

```
ifrs9-credit-risk-bi/
├── src/ifrs9_credit_risk_bi/
│   ├── sql/01_staging … 06_marts.sql   # the warehouse
│   ├── generator.py     # three years of a synthetic bank
│   ├── warehouse.py     # runs the SQL in order
│   ├── semantic.py      # metrics, dimensions, query builder
│   ├── security.py      # users and row-level rules
│   ├── reference.py     # independent NumPy calculation
│   ├── validation.py    # the twelve controls
│   ├── dashboard.py, template.html, metrics.js
│   └── cli.py
├── tests/               # 53 tests
├── reports/             # one dashboard per user
└── docs/
```

## 🎯 Skills demonstrated

- **Dimensional modelling:** periodic snapshot, movement fact at account grain, validity intervals for models and scenarios, marts at dashboard grain.
- **SQL beyond reporting:** macros, struct lists with lambdas, windowed probation, counterfactual recalculation.
- **Trustworthy numbers:** reconciliation to the general ledger, an independent implementation, and controls that are themselves tested by breaking the data.
- **Finance literacy:** IFRS 9 staging, cost of risk, coverage, vintage analysis, model calibration, and the link from the balance sheet to the income statement.
- **Telling the story:** plain-language charts, definitions beside the figures, and recommendations.

## 🧪 Running tests

```bash
make test
```

53 tests: the formula on hand-worked cases and with Hypothesis, staging and probation, driver attribution, vintage and calibration counts checked in pandas, security that a filter cannot widen, the dashboard's JavaScript compared with the semantic layer (needs Node), and five kinds of broken input that the controls must catch.

## 📄 License

MIT. Pennard Group, its brands and all data are invented. This is a portfolio project, not accounting advice.
