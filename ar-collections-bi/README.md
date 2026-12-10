# 💷 Accounts Receivable Collections BI

[![CI](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![DuckDB](https://img.shields.io/badge/DuckDB-periodic%20snapshots-FFF000?logo=duckdb&logoColor=black)
![SQL](https://img.shields.io/badge/SQL-GROUPING%20SETS%20%C2%B7%20windows-336791)
![Plotly](https://img.shields.io/badge/Plotly-offline%20dashboard-3F4F75?logo=plotly&logoColor=white)

A finance BI solution for **Holloway Trade Supplies**, a fictional UK builders' merchant with
420 trade accounts, four regions and six credit controllers. Two and a half years of synthetic
sales ledger (47,000 invoices, 51,000 receipts) are modelled in DuckDB as a star schema. SQL
marts rebuild the aged debt at every month end, and one governed view calculates DSO,
collection effectiveness and ageing for the whole business, each region, segment and collector.
The output is a CLI, report-ready charts and an offline interactive dashboard with a
customer worklist for the credit control team.

## 🧩 Business problem

Cash is tight and the finance director has noticed that receivables keep growing faster than
sales. Credit control works from an aged-debt export that only shows *today's* balances, so
nobody can say whether DSO is getting worse, which customers or controllers are behind it,
or how much is stuck in disputes. Each controller also chases accounts in their own order.
The business needs **trusted month-end AR KPIs with history**, a breakdown that shows *where*
collection is slipping, and **a ranked worklist with a next action for every overdue
account**.

![Dashboard: KPI tiles with RAG status, DSO trend, ageing, cash in vs invoiced and the customer worklist](docs/images/dashboard_overview.png)

## 🎯 Skills demonstrated

- **Dimensional modelling.** Transaction facts for invoices and receipts, two periodic
  snapshot facts built in SQL (invoice × month end and customer × month end), a role-playing
  date dimension and a banding dimension for ageing buckets.
- **Advanced SQL.** `GROUPING SETS` with `GROUPING()` for every slice in one pass, `LAG` and
  framed window sums for rolling 3-month DSO, running totals with `QUALIFY` to find the date an
  invoice was paid in full, `RANK` and Pareto windows, `FILTER` aggregates and range joins.
- **Finance KPI definition.** DSO, best possible DSO, average days delinquent, collection
  effectiveness index (CEI), ageing and dispute rate, each with a target and RAG rule in one
  semantic layer that also generates the KPI catalogue.
- **Dashboard design.** KPI tiles with target, change and status (icon and label, not only
  colour), one view filter that drives every chart, and drill-down to an account worklist.
- **Data quality and reconciliation.** Ten checks run on every build, including the AR
  roll-forward for every slice and month and an independent pandas recalculation.
- **Turning analysis into action.** Findings come with numbers, a cash value and a
  recommendation for the credit control team.

## ✨ Features

| Area | What it does |
|---|---|
| Data generation | Seeded generator (`data_generator.py`) with built-in effects: a housebuilder slowdown from April 2026, risk-band lateness and bad debt, one overloaded collector, dispute delays by reason, Christmas slippage |
| Warehouse | `sql/schema.sql`: 4 dimensions and 2 transaction facts with primary keys, foreign keys and CHECK constraints, loaded in dependency order |
| Snapshot marts | `sql/marts/`: month-end ageing replayed from transactions, and an additive customer × month fact |
| Reporting views | 7 documented views in `sql/views/`: invoice lifecycle, governed monthly KPIs, ageing, customer risk worklist, collector scorecard, payment behaviour, dispute Pareto |
| Semantic layer | `metrics.py`: 8 KPIs with definitions, formulas, targets and RAG rules |
| Dashboard | One offline HTML file: 6 KPI tiles, DSO trend, ageing, invoiced vs collected, and a worklist, all filtered by a 15-option view (business, region, segment, collector) |
| Charts | 5 PNG charts for reports, rendered headless with matplotlib |
| Quality | 10 reconciliation checks after every build (`ar-bi check`); the build fails if any fails |
| Docs | [docs/KPI_DEFINITIONS.md](docs/KPI_DEFINITIONS.md) (generated from code) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |

## 🏛 Architecture

```mermaid
flowchart LR
    GEN[Seeded generator<br/>data_generator.py] --> LOAD[Load in FK order<br/>sql/schema.sql]
    LOAD --> DIMS[dim_date · dim_customer<br/>dim_collector · dim_ageing_bucket]
    LOAD --> TX[fact_invoice · fact_payment]
    TX --> SNAP[fact_ar_snapshot<br/>open invoice × month end]
    SNAP --> CM[fact_ar_customer_month<br/>additive flows + balances]
    TX --> CM
    CM --> KPI[v_ar_kpi_monthly<br/>GROUPING SETS · DSO · CEI]
    SNAP --> AGE[v_ageing_monthly]
    TX --> LIFE[v_invoice_lifecycle] --> RISK[v_customer_risk<br/>worklist + next action]
    KPI --> SEM[Semantic layer<br/>targets · RAG]
    SEM & AGE & RISK --> DASH[Offline Plotly dashboard]
    KPI & AGE --> PNG[PNG charts]
    KPI & SNAP --> DQ[10 reconciliation checks]
```

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/ar-collections-bi && pip install -e .
ar-bi build        # generate the ledger, build warehouse/ar.duckdb, run the quality checks
ar-bi dashboard    # write dashboard/index.html (works offline: double-click it)
ar-bi kpis --by "segment=Housebuilder"
```

## 🖥 Example output

Real output from `ar-bi build`, `ar-bi kpis`, `ar-bi scorecard` and `ar-bi worklist --top 8`
(seed 42, as of 30 November 2026):

```text
etl_batch                        1 rows
dim_date                     1,004 rows
dim_ageing_bucket                5 rows
dim_collector                    6 rows
dim_customer                   420 rows
fact_invoice                46,983 rows
fact_payment                50,701 rows
fact_ar_snapshot            80,895 rows
fact_ar_customer_month      12,180 rows
Warehouse written to warehouse/ar.duckdb
[PASS] No invoice is paid more than its amount: ok
[PASS] No payment before its invoice date: ok
[PASS] Payment customer matches invoice customer: ok
[PASS] Due date equals invoice date plus customer terms: ok
[PASS] No transaction after the as-of date: ok
[PASS] Ageing buckets do not overlap: ok
[PASS] AR roll-forward: opening + invoiced - collected - written off = closing: ok
[PASS] Every slice sums to the business total: ok
[PASS] Ageing buckets sum to closing AR: ok
[PASS] Latest AR matches an independent pandas recalculation: pandas £10,259,926.79 vs SQL £10,259,926.79

KPIs for all customers · Nov 2026
  Accounts receivable                  £10.26m                 -
  Cash collected                        £4.56m                 -
  DSO (3-month)                      61.5 days   target 58     amber
  Average days delinquent            15.4 days   target 12     red
  Collection effectiveness (CEI)         64.2%   target 72     red
  Overdue AR %                           25.0%   target 20     amber
  AR over 90 days %                       1.2%   target 1      amber
  Disputed AR %                           8.2%   target 7      amber

collector_name         team_region  accounts closing_ar  overdue_pct  over_90_pct  dso_days  dso_change  cei_3m_avg collected_3m  cei_rank
    Priya Shah London & South East        60     £1.38m         16.2          0.3      54.5        -2.4        74.9       £2.07m         1
  Gareth Lewis               North        68     £1.62m         20.6          0.4      56.6         1.8        73.0       £2.41m         2
  Aisha Okafor            Midlands        99     £3.34m         24.9          1.1      66.9         5.7        65.7       £4.63m         3
 Callum Fraser            Scotland        51     £1.06m         27.3          3.8      64.7         3.9        62.8       £1.41m         4
   Hannah Reid               North        48     £1.06m         28.6          1.4      59.3         0.8        61.8       £1.55m         5
    Tom Barker London & South East        94     £1.81m         32.1          1.2      62.8        -1.1        60.6       £2.56m         6

 rank                customer_name      segment              region band  overdue  over_90  limit_pct  days_late                       next_action
    1              Stanton Estates Housebuilder            Midlands    C 175867.0      0.0       98.0       27.1      Escalate: call and statement
    2                    Ivy Homes Housebuilder            Midlands    C  92210.0  12395.0       98.9       21.6      Escalate: call and statement
    3                Elmwood Homes Housebuilder            Scotland    C  84979.0      0.0       62.8       25.0      Escalate: call and statement
    4     Ashford Homes (Midlands) Housebuilder            Midlands    B  82091.0  10119.0       80.1       20.5      Escalate: call and statement
    5 Fairfield Estates (Midlands) Housebuilder            Midlands    D  78633.0      0.0       98.9       37.7      Escalate: call and statement
    6       Ashford Living (North) Housebuilder               North    C  59155.0      0.0      151.2       23.4 Credit hold until overdue cleared
    7         Stanton Developments Housebuilder London & South East    C  54010.0  14477.0      122.7       31.3 Credit hold until overdue cleared
    8            Hart Developments Housebuilder               North    A  52931.0      0.0       86.4       12.7                    Reminder email
```

Choosing **Segment: Housebuilder** in the view filter redraws every tile, chart and the worklist:

![Dashboard filtered to housebuilders: DSO 80.7 days and a worklist of 61 overdue accounts](docs/images/dashboard_housebuilder.png)

| | |
|---|---|
| ![DSO trend against best possible DSO and target](docs/images/dso_trend.png) | ![AR by ageing bucket](docs/images/ageing_profile.png) |
| ![Days late by customer segment](docs/images/segment_days_late.png) | ![CEI by credit controller](docs/images/collector_cei.png) |
| ![Disputed invoice value by reason](docs/images/dispute_reasons.png) | |

## 📊 Key insights

All figures come from the seeded run above (synthetic data).

1. **DSO has broken its target and the cause is late payment, not sales mix.** DSO averaged
   56.4 days from January 2025 to May 2026, then 61.0 days from June, reaching **61.5 days** in
   November (target 58). Best possible DSO stayed between 42 and 47 days, so the rise is in
   average days delinquent (15.4 days, target 12). At £167k of credit sales a day, the 3.5 days
   above target tie up about **£580k** of cash.
2. **Housebuilders drive it.** They hold 58% of AR and 61% of the overdue balance. Their
   value-weighted lateness rose from 12.6 days (before Q2 2026) to **21.8 days** since July,
   while every other segment held steady or improved. Housebuilder DSO is 80.7 days on 60-day
   terms, and all 8 of the largest overdue accounts are housebuilders.
3. **Portfolio size shows in collection results.** In London & South East, Tom Barker manages
   94 accounts and has a 3-month CEI of **60.6%** with 32.1% of his book overdue. Priya Shah,
   with 60 accounts in the same region, has **74.9%** CEI and 16.2% overdue.
4. **Disputes are a process problem.** £841k (8.2%) of AR sits on disputed invoices. Pricing
   discrepancies are 41% of disputed value and are paid **44 days later** than clean invoices;
   short deliveries add 30 days.
5. **The worklist focuses the effort.** The top 20 accounts hold 42.9% of overdue debt. 109
   accounts need a call, statement or credit hold (£1.72m overdue), and risk band D customers
   caused 81% of the £353k written off since January 2025.

**Recommendations:**
- Put housebuilders on a weekly call cycle with statements at day 45, and review their credit
  limits now: 5 of the top 8 are at 98% of their limit or above.
- Move about 17 accounts from Tom Barker to Priya Shah so both carry about 77, and track CEI
  by controller each month on this dashboard.
- Fix pricing at source: check quotes against the price file before invoicing, and set a
  10-working-day SLA for disputes with sales.

## 🛠 Usage

| Command | What it does |
|---|---|
| `ar-bi build [--seed N]` | Generate the ledger, rebuild the warehouse and run the quality checks (exit 1 on any failure) |
| `ar-bi check` | Run the 10 reconciliation checks |
| `ar-bi kpis [--by "region=North"]` | Latest-month KPIs with targets and RAG status, for the business or one slice (`region`, `segment`, `collector`) |
| `ar-bi scorecard` | Credit controller scorecard with DSO change and CEI rank |
| `ar-bi worklist [--top 10]` | Largest overdue accounts with limit use, lateness and next action |
| `ar-bi dashboard [--out dashboard]` | Write the offline interactive dashboard |
| `ar-bi charts [--out docs/images]` | Write the PNG charts |
| `ar-bi docs` | Regenerate `docs/KPI_DEFINITIONS.md` from the semantic layer |
| `--db PATH` | Use a different warehouse file (default `warehouse/ar.duckdb`) |

`python -m ar_collections_bi <command>` works too.

## 🗂 Project structure

```text
ar-collections-bi/
├── src/ar_collections_bi/
│   ├── __init__.py            # package version
│   ├── __main__.py            # python -m entry point
│   ├── cli.py                 # ar-bi command
│   ├── data_generator.py      # seeded synthetic sales ledger
│   ├── warehouse.py           # DuckDB build: schema, FK-ordered load, marts, views
│   ├── metrics.py             # semantic layer: KPI registry, targets, RAG, catalogue
│   ├── quality.py             # reconciliation checks
│   ├── dashboard.py           # dashboard payload and HTML rendering
│   ├── charts.py              # matplotlib PNG charts
│   └── templates/dashboard.html
├── sql/
│   ├── schema.sql             # 4 dimensions + 2 transaction facts with PK/FK/CHECK
│   ├── marts/                 # 2 periodic snapshot facts built from transactions
│   └── views/                 # 7 reporting views, created in file order
├── tests/                     # 46 pytest tests, 99% coverage
├── docs/
│   ├── ARCHITECTURE.md        # model, grain decisions, trade-offs
│   ├── KPI_DEFINITIONS.md     # generated KPI catalogue
│   └── images/                # dashboard screenshots and charts
├── pyproject.toml
├── LICENSE
└── README.md
```

## 🧪 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest            # 46 tests with coverage
```

The tests include a hand-made three-invoice ledger whose snapshot, DSO (40.0 days), best
possible DSO (15.0), CEI (44.4%) and settlement dates are checked against hand calculations,
plus tests that corrupt a copy of the data and prove the quality checks catch it.

## 📄 License

MIT. See [LICENSE](LICENSE).
