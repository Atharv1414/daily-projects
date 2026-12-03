# 👥 Workforce & Gender Pay Gap BI

A people-analytics mart for Calderbrook Group, an invented UK employer of about 1,700 staff across retail, distribution, customer service, technology and corporate functions. Raw HRIS events, payroll lines and applicant-tracking data go into a DuckDB warehouse built with documented SQL: a type 2 slowly changing employee dimension derived from an event log, a recursive organisation hierarchy, monthly headcount snapshots, transaction and accumulating-snapshot facts, and marts for the **UK statutory gender pay gap**, attrition and recruitment. A semantic layer gives every KPI one definition, every query goes through row-level security, and a validation suite reconciles the published pay gap against an independent pandas implementation, year by year.

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph Sources[Raw extracts]
        E[HRIS event log<br/>16k events, re-sends,<br/>back-dated corrections]
        P[Payroll<br/>104k monthly lines]
        A[ATS<br/>2.6k requisitions,<br/>44k applications]
        O[Org units + grades]
    end
    E --> S[01 staging<br/>dedupe, latest correction wins]
    S --> D[03 dim_employee<br/>SCD2 from events]
    O --> H[02 dim_org<br/>recursive paths]
    D --> F[04 facts<br/>headcount snapshot, movements,<br/>pay, recruitment]
    P --> F
    A --> F
    H --> F
    F --> M[05 marts<br/>gender pay gap, attrition,<br/>headcount ROLLUP, funnel]
    M --> SL[Semantic layer<br/>metric definitions]
    F --> SL
    SL --> RLS{Row-level security<br/>org subtree + pay permission}
    RLS --> DB[Plotly dashboard<br/>per user]
    RLS --> CLI[wpg CLI]
    M --> V[Validation<br/>reconcile vs pandas reference]
```

Design decisions, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** BI Developer · **Stack:** Python, DuckDB SQL (SCD2 from an event log with `last_value IGNORE NULLS`, recursive CTE, range joins, `QUALIFY`, `NTILE`, `GROUPING SETS`/`ROLLUP`, `FILTER`), pandas, Plotly, matplotlib, pytest + Hypothesis.

## 🧩 The problem

Every UK employer with 250 or more staff must publish six gender pay gap figures each year, calculated exactly as the 2017 regulations set out: who counts, what counts as pay, how hourly rates are worked out, how quartiles are cut. Getting them wrong is a reputational risk, and the calculation sits on top of messy HR data: events keyed in late, duplicated, or corrected after the fact. The People team also needs the everyday picture (headcount, turnover, recruitment) without each manager seeing more than their own part of the organisation, and without anyone seeing pay unless they are allowed to. The question for the BI developer: *can we produce figures that are right, reproducible, secured and explainable, from data we do not control?*

## ✨ Features

- **Event log to SCD2:** the employee dimension is derived from the HRIS log: state carried forward with `last_value(... IGNORE NULLS)`, same-day events applied in a fixed precedence, contiguous `valid_from`/`valid_to` intervals, one current row per person. Re-sends are removed and the latest-recorded correction wins.
- **Organisation hierarchy:** a recursive CTE flattens five levels into materialised paths, which drive row-level security by subtree.
- **Facts at three grains:** a periodic snapshot (101k person-months, via a range join of month ends to SCD2 intervals), a transaction fact of movements, payroll lines, and an accumulating snapshot of every application with a date per stage.
- **Statutory gender pay gap, five years:** snapshot 5 April; relevant and full-pay relevant employees; ordinary pay (basic plus allowances, no overtime) converted to an hourly rate with the regulations' 7-day formula, pro-rated for joiners; mean and median gaps; pay quartiles with ties split evenly between men and women; bonus gaps and the share of each gender paid a bonus over the 12 months.
- **Attrition and workforce marts:** rolling 12-month and voluntary turnover per division and for the group (`GROUPING SETS`), headcount/FTE/part-time/female share with `ROLLUP` subtotals.
- **Recruitment funnel:** conversion at each stage, offer acceptance, hires per 1,000 applications and median days from opening to acceptance, by division and source.
- **Semantic layer:** 14 documented metrics; mixing incompatible facts, unknown dimensions and empty filters are errors; headcount is treated as semi-additive (never summed across months); all filter values are bound parameters.
- **Row-level security:** executives see everything, HR business partners their divisions, a site manager only their site; pay metrics need an explicit permission. The dashboard is built per user and drops the pay pages for users without it.
- **Validation:** 14 checks after every build: staging uniqueness, SCD2 contiguity, one current row, recruitment stage order, plausible hourly rates, quartile sizes, divisions summing to the group, headcount reconciled to raw hire and leaver dates, the dashboard tile reconciled to the fact, and each year's pay gap reconciled to an independent pandas calculation from the raw extracts.

## 🚀 Quick start

```bash
make install
make validate     # builds in memory (about 2.6 s) and runs every check
make gpg          # the statutory report
make dashboard    # reports/dashboard/<user>/index.html and docs/*.png
.venv/bin/wpg metrics headcount pct_female --by division --as hrbp.frontline
```

## 📊 Key insights

Real output from `wpg gpg` and the marts (seed 7):

```text
 report_year  full_pay_relevant  mean_gap_pct  median_gap_pct  bonus_mean_gap_pct  bonus_median_gap_pct  pct_male_bonus  pct_female_bonus
        2022               1761           6.0             5.2                19.2                  38.6            69.5              64.7
        2023               1652           6.2             3.3                24.2                  38.5            70.7              66.2
        2024               1673           5.4             2.2                24.7                  30.4            72.7              70.9
        2025               1635           5.8             4.6                18.9                  35.1            74.2              69.7
        2026               1653           7.6             8.1                19.7                  39.8            74.3              69.0

 quartile_name  employees  pct_female  pct_male
         Lower        414        52.9      47.1
  Lower middle        413        46.2      53.8
  Upper middle        413        45.8      54.2
         Upper        413        39.0      61.0
```

![Gender pay gap trend](docs/gpg_trend.png)
![Pay quartiles 2026](docs/gpg_quartiles_2026.png)

1. **The gap is about who is in which job, not pay for the same job.** Women are 52.9% of the lowest-paid quarter and 39.0% of the highest. Part-time work is concentrated in the frontline grades, and the female share falls from about half in G1–G4 to about a third in G7 and G9 (chart below). Medians move a lot from year to year in a population of about 1,650 (between 2.2% and 8.1% over five years), so the mean gap, steady between 5.4% and 7.6%, is the better guide to the trend.
2. **The bonus gap (19.7% mean, 39.8% median) is driven by eligibility.** Bonus targets rise with grade and only G3 and above have one (G1 and G2 staff can earn a £250 store voucher), so the bonus gap follows the grade mix; 74.3% of men and 69.0% of women received a bonus.
3. **Turnover is a frontline problem:** Customer Service loses 40.7% of its people a year and Distribution 30.8%, against 9.0% in Technology; 31% of leavers in the last year had been with the company less than a year.
4. **Referrals are the best recruitment source by far:** 92.7 hires per 1,000 applications, against 34.8 to 39.2 for every other source, with the same time to hire (median 31 days).

| | |
|---|---|
| ![Women and part-time share by grade](docs/grade_mix.png) | ![Rolling turnover by division](docs/turnover_by_division.png) |
| ![Headcount by division](docs/headcount_by_division.png) | ![Hires per 1,000 applications by source](docs/hires_by_source.png) |

**Recommendations** (for the narrative published with the figures): open more part-time roles at G4 to G6, where the female share drops; publish the bonus eligibility rules alongside the bonus gap; target first-year retention in Customer Service and Distribution, where most turnover sits; and extend the referral scheme, which converts at more than twice the rate of any other source. **Caveats:** the data is synthetic, the gap is a population measure rather than an equal-pay audit, and 20 employees without a recorded binary gender are counted but cannot be placed.

### Row-level security and validation, as run

```text
$ wpg metrics headcount pct_female --as mgr.calder-park --by grade_band
       grade_band  headcount  pct_female
        Frontline         75        21.3
     Professional         39        25.6
Senior leadership          5         0.0

$ wpg metrics median_hourly_pay --as mgr.calder-park
error: mgr.calder-park may not see pay metrics

$ wpg validate
PASS  SCD2 versions are contiguous and never overlap  (0 broken intervals)
PASS  headcount on 2026-11-30 matches the raw hire and leaver dates  (warehouse 1698, raw 1698)
PASS  2026 gender pay gap matches the independent calculation  (SQL mean 7.6/median 8.1, pandas mean 7.6/median 8.1; quartiles (52.9, 46.2, 45.8, 39.0) vs (52.9, 46.2, 45.8, 39.0))
...
14/14 checks passed
```

The reconciliation earned its place during development: it caught a headcount that was off by one between builds (two HR events on the same day were applied in storage order) and a quartile boundary that moved because SQL and Python round half-pennies differently. Both are fixed and documented in the architecture notes.

Build timings (`wpg build`, Apple M-series laptop): generating the raw data takes 2.3 s; loading and running all five SQL layers takes 0.24 s for 16k events, 104k payroll lines and 44k applications.

## 🏗 Project structure

```text
workforce-pay-gap-bi/
├── src/workforce_pay_gap_bi/
│   ├── generator.py        seeded HRIS, payroll and ATS extracts with realistic mess
│   ├── sql/01_staging.sql  dedupe and corrections
│   ├── sql/02_dimensions.sql  org hierarchy (recursive), grades, months
│   ├── sql/03_dim_employee.sql  SCD2 from the event log
│   ├── sql/04_facts.sql    headcount snapshot, movements, pay, recruitment
│   ├── sql/05_marts.sql    gender pay gap, attrition, headcount rollup, funnel
│   ├── warehouse.py        load raw, run layers, timings and row counts
│   ├── semantic.py         metric definitions and secured query builder
│   ├── security.py         users, org-subtree scope, pay permission
│   ├── gpg.py              independent pandas pay gap calculation
│   ├── validation.py       structural and reconciliation checks
│   ├── dashboard.py        per-user Plotly pages and README charts
│   └── cli.py              wpg build | validate | gpg | metrics | dashboard
├── tests/                  36 tests, incl. a hand-worked pay gap example
├── reports/dashboard/      rendered dashboards for the CEO and a site manager
├── docs/                   ARCHITECTURE.md and charts
└── pyproject.toml, Makefile
```

## 🎯 Skills demonstrated

- **Dimensional modelling:** an SCD2 dimension derived from an event stream, conformed organisation and grade dimensions, and the three classic fact types (periodic snapshot, transaction, accumulating snapshot) at clearly stated grains.
- **Advanced SQL:** window functions with `IGNORE NULLS`, `QUALIFY`, recursive CTEs, interval range joins, `NTILE` with deliberate tie handling, `FILTER`, `GROUPING SETS` and `ROLLUP`.
- **Regulatory reporting:** a statutory calculation implemented from the rules (population, pay definitions, hourly formula, quartiles, bonus window), with the judgement calls documented.
- **Governed self-service:** a semantic layer with one definition per KPI, semi-additive measures handled correctly, row-level security by organisation subtree, and column-level protection for pay.
- **Trustworthy numbers:** reconciliation against an independent implementation and against source, structural tests on the model, a hand-worked example, and determinism that the tests enforce.
- **Communicating results:** charts and a dashboard aimed at the People team and the board, with findings, recommendations and caveats written for a non-technical reader.

## 🧪 Running tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q        # 36 tests, about 7 s
```

## 📄 License

MIT. See [LICENSE](LICENSE). Calderbrook Group and every employee in it are invented.
