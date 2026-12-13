# 🧮 Fellmoor Mutual: Claims Reserving Triangles in SQL

An insurance reserving pack built entirely in dbt and DuckDB SQL for Fellmoor Mutual, a fictional UK motor and home insurer. The project starts from about 300,000 messy claim transactions, which include re-sent rows, payment reversals, recoveries and mixed-case codes. From those it builds paid and incurred development triangles as at any valuation date. It then selects development factors and fits a tail curve, and projects every accident quarter to ultimate with chain ladder, Bornhuetter-Ferguson, Benktander and Cape Cod. Mack's formula supplies the uncertainty, including the covariance between origins. Because the data is simulated with its future, the project can also do what real reserving teams cannot: score every method against the true ultimate. The result is **£56.7m of reserves** (CV 4.7%). For the three immature bodily-injury quarters, the honest finding is that **plain BF with a stale plan loss ratio is 18.5% too high, and Cape Cod halves that error**.

![Share of ultimate developed by age](docs/development_patterns.png)

## 🏛 Architecture

```mermaid
flowchart LR
    G[generated<br/>claims, transactions,<br/>premium, inflation] --> S[staging<br/>dedupe, normalise,<br/>paid vs case split]
    S --> T[intermediate<br/>as-at triangles x valuation,<br/>factors, tail, CDFs,<br/>recursive projection, Mack]
    T --> M[marts<br/>chain ladder, BF, Benktander,<br/>Cape Cod, Mack, AvE,<br/>hindsight, reserve summary]
```

The full lineage, design decisions and trade-offs are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Data Analyst · **Stack:** SQL (dbt 1.12 + DuckDB): window functions, recursive CTEs, `UNPIVOT`/`PIVOT`, `ROLLUP`, `QUALIFY`, `FILTER`, regression aggregates, lateral `VALUES`; dbt unit tests, generic and singular tests; SQLFluff

## 🧩 The problem

At each quarter end an insurer must hold enough money for claims that have already happened: those reported but not settled, and those not yet reported (IBNR). The reserving committee asks four questions:

1. How much will each line's claims finally cost, and so how much reserve is needed?
2. How uncertain is that figure, and what is a prudent booking point?
3. Did last year's factors predict this year's development (actual vs expected)?
4. Which method should be trusted for the young accident quarters?

## ✨ Features

- **Data generated in SQL**, deterministic via `hash()`. It contains 60,000 claims over four lines with realistic reporting and settlement delays, lognormal severities and case reserves that start biased (bodily injury is under-reserved early). It also has payments inflated by a monthly index with a 2022-23 spike, salvage recoveries, a January 2024 storm, re-sent claims and transactions, and payment reversals. `claim_count` scales it.
- **As-at triangles** for several valuation dates from one transaction table. A test proves that history is immutable: every cell the prior valuation saw is identical today.
- **Factor selection**: volume-weighted (all origins and latest 8 diagonals), simple and medial averages, with an incurred floor once development is mature.
- **Tail factor** from an exponential decay fit (`regr_slope` on ln(f − 1)), extended 40 quarters.
- **Recursive CTE** that completes each triangle to a square for Mack and actual-vs-expected.
- **Methods**: chain ladder (paid and incurred), Bornhuetter-Ferguson, Benktander, and Cape Cod (Stanard-Bühlmann) with a data-driven loss ratio.
- **Mack (1993)** standard errors per origin and per line with the covariance term, a CV and a lognormal 75th percentile.
- **Actual vs expected** for the prior valuation's predictions over the next 4 quarters.
- **Hindsight**: every method against the simulated true ultimate.
- **Reserve summary** with `ROLLUP` totals and a reporting-delay report with percentiles.

## 🚀 Quick start

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/dbt build --profiles-dir .          # generates the data, builds 29 models, runs 62 tests
duckdb target/warehouse.duckdb -c "select * from marts.rpt_reserve_summary"
```

`make big` rebuilds with 500,000 claims. `make charts` redraws the PNGs (needs `pandas matplotlib`).

## 📊 Key insights

All numbers below come from querying the built marts at the 30 September 2026 valuation (60,000 claims, about 306,000 transaction rows before deduplication).

**Reserve summary** (`marts.rpt_reserve_summary`, £m):

```text
          line_code  premium_m  paid_m  case_m  ibnr_m  reserve_m  ulr_pct  cv_pct  p75_m  origins_on_bf
     home_buildings     146.27   68.50    3.62    1.70       5.33     50.5    10.8   5.69            0.0
      home_contents      28.58   13.50    0.23    0.05       0.28     48.2    28.3   0.32            0.0
motor_bodily_injury     242.15  115.36   20.23   28.15      48.38     67.6     5.3  50.07            3.0
   motor_own_damage     140.63   76.52    2.39    0.35       2.74     56.4    16.7   3.02            0.0
          all_lines     557.63  273.88   26.48   30.25      56.72     59.3     4.7  58.48            3.0
```

- **Bodily injury is the reserve.** It is 85% of the £56.7m and 93% of the IBNR. Its median reporting delay is 92 days, against 6 to 17 days for the other lines, and only 2% of its ultimate is paid in the accident quarter.
- **Uncertainty is modest in total.** Mack gives a total-reserve CV of 4.7% and a 75th percentile of £58.5m (+£1.8m). Ignoring the covariance between origins would understate bodily-injury incurred SE by 11% (£1.09m against £1.22m).

**Hindsight** (`marts.fct_hindsight`), for the three bodily-injury origins below 60% developed:

```text
               method  n  abs_err_pct  bias_pct
chain_ladder_incurred  3         8.20     -0.38
             cape_cod  3         9.11      9.11
           benktander  3        12.93     12.93
 bornhuetter_ferguson  3        18.52     18.52
    chain_ladder_paid  3        21.90     -1.93
```

![Hindsight error by method](docs/hindsight_by_method.png)

- **BF is only as good as its prior.** The plan loss ratio for bodily injury is 70%, but those quarters are truly running at 53% to 56%, so BF overstates them by 18.5% (£3.7m). Cape Cod estimates the ratio from the data (61.5%) and halves the error. Paid chain ladder is the noisiest at 21.9%, as expected with a CDF of 45 at age 1.
- **Recommendation:** refresh the BF prior from recent experience or adopt Cape Cod for immature origins, and keep incurred chain ladder as the cross-check. The selection rule was left unchanged in the code, because tuning it on hindsight would be cheating (see ARCHITECTURE.md).
- Across all origins, the selected ultimate is within 0.3% of the truth for every line except bodily injury (3.6%).

**Actual vs expected** (`marts.fct_actual_vs_expected`, development over the 4 quarters after the prior valuation):

```text
          line_code  measure  expected_k  actual_k   ave
     home_buildings incurred      1439.0    1674.0 1.163
     home_buildings     paid      4452.0    4804.0 1.079
motor_bodily_injury incurred     15192.0   14557.0 0.958
motor_bodily_injury     paid     24957.0   20708.0 0.830
   motor_own_damage     paid      2487.0    2779.0 1.117
```

![Actual vs expected](docs/actual_vs_expected.png)

- Bodily-injury payments came in **17% slower** than the prior factors predicted, while incurred was close (0.96). That pattern is slower settlement, not cheaper claims, so it should not be released as profit.
- Home buildings incurred developed 16% more than expected, which is consistent with the storm claims still being re-estimated.

**Motor bodily injury incurred triangle** (`analyses/triangle_pivot.sql`, £k, last 9 origins, ages 1 to 8):

```text
accident_quarter      1      2      3      4      5      6      7      8
          2024Q3 1169.0 2920.0 4011.0 4439.0 4814.0 5015.0 5212.0 5400.0
          2024Q4 1133.0 2776.0 3767.0 4474.0 4746.0 5081.0 5246.0 5404.0
          2025Q1 1065.0 3102.0 4117.0 4880.0 5416.0 5883.0 6115.0    NaN
          2025Q2 1808.0 3788.0 4888.0 5752.0 6217.0 6693.0    NaN    NaN
          2025Q3 1406.0 3357.0 4286.0 5294.0 5874.0    NaN    NaN    NaN
          2025Q4 1107.0 3311.0 4530.0 5271.0    NaN    NaN    NaN    NaN
          2026Q1 1004.0 3129.0 4468.0    NaN    NaN    NaN    NaN    NaN
          2026Q2 1171.0 2797.0    NaN    NaN    NaN    NaN    NaN    NaN
          2026Q3 1019.0    NaN    NaN    NaN    NaN    NaN    NaN    NaN
```

**Scale:** `dbt build` with 60,000 claims takes 5.0 s; with 500,000 claims (2.56m transaction rows) it takes 7.5 s, with every model and test passing (Apple silicon, 4 threads).

## 🏗 Project structure

```text
models/
  generated/      gen_claims_index, raw_claims, raw_claim_transactions, raw_earned_premium
  staging/        stg_claims, stg_claim_transactions, stg_earned_premium (+ 2 unit tests)
  intermediate/   int_valuations, int_claim_movements, int_triangle_cells, int_triangle_long,
                  int_link_ratios, int_development_factors, int_tail_factors,
                  int_cumulative_factors, int_projected_square, int_mack_parameters (+ 2 unit tests)
  marts/          dim_line_of_business, dim_accident_quarter, fct_triangle, fct_chain_ladder,
                  fct_bornhuetter_ferguson, fct_mack_origin, fct_mack_line, fct_reserve_selection,
                  fct_actual_vs_expected, fct_hindsight, rpt_reserve_summary, rpt_reporting_delay
                  (+ 3 unit tests, exposure: quarterly_reserving_pack)
macros/           quarter maths, pence-to-pounds, deterministic random draws, generic tests
tests/            11 singular tests (reconciliation, immutability, CDF recomputation, ...)
analyses/         triangle_pivot.sql
scripts/          make_charts.py
```

## 🎯 Skills demonstrated

- **Analytical SQL at depth:** running totals over generated grids, `UNPIVOT`/`PIVOT`, reverse log-sum windows for products, a recursive CTE that completes the square, `regr_slope`/`regr_r2` for the tail fit, `FILTER` aggregates, `ROLLUP` totals and `quantile_cont` percentiles.
- **Statistics, not just sums:** Mack's standard error with the covariance between origins, lognormal percentiles, and actual-vs-expected used as a model check.
- **Judgement and honesty:** the selected method was beaten in hindsight, the reason was found (a stale prior), and the fix was recommended rather than quietly fitted to the answer.
- **Data quality:** re-sent claims and transactions, reversals, mixed-case codes and missing regions are handled in staging. Tests reconcile the triangles to the ledger to the penny.
- **dbt engineering:** layered models, 7 unit tests on hand-calculated cases, 55 data tests (generic, custom generic and singular), documented columns, an exposure and lint-clean SQL.

## 🧪 Running tests

```bash
.venv/bin/sqlfluff lint models tests analyses
.venv/bin/dbt build --profiles-dir .
```

That runs 62 tests: 7 dbt unit tests (dedupe, link ratios, factor averages, chain ladder, BF/Benktander/Cape Cod, method selection) and 55 data tests. The data tests include reconciliation of the latest diagonal to transactions, immutability of past cells across valuations, a recursive recomputation of every CDF, Mack covariance sign, `ROLLUP` totals and a regression guard that the selected ultimate stays within 5% of the truth.

## 📄 License

MIT. Fellmoor Mutual is fictional, and the data is simulated in SQL.
