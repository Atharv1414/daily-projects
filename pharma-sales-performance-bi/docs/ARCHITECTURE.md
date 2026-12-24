# Architecture

```
data_generator.py ──► DuckDB star schema (sql/schema.sql) ──► SQL views (sql/views/*.sql)
  seeded patient-flow     4 dimensions, 5 facts                 v_account_month
  simulation                                                    v_reporting_period
                                                                v_kpi_region_ytd
                                                                v_account_scorecard
                                                                v_segment_summary
                                                                v_monthly_trend
                                        ┌───────────────────────────┼──────────────────────────┐
                                        ▼                           ▼                          ▼
                             dashboard.py (HTML)          excel_export.py (openpyxl)     charts.py (PNG)
                             metrics.py (findings)
```

## Star schema

| Table | Grain | Key columns |
|---|---|---|
| `dim_month` | calendar month | `month_key` (yyyymm), year, quarter, label |
| `dim_region` | sales region | region, nation |
| `dim_account` | hospital account | code, name, region, segment (specialist centre, teaching hospital, district general) |
| `dim_product` | brand in the treatment class | name, `is_own_brand` |
| `fact_sales` | account × month | units, gross sales, net sales (our brand) |
| `fact_market_units` | account × month × product | units for every brand in the class |
| `fact_patients` | account × month | new starts, stops, active patients, eligible patients |
| `fact_field_calls` | account × month | calls |
| `fact_region_target` | region × month | target units, target net sales (budget year) |

Facts that share the account × month grain are joined once in `v_account_month`; a test checks the join
does not fan out (row count and unit total equal `fact_sales`). Targets live at a coarser grain (region) and
are joined only after aggregating to region, which is why the dashboard hides attainment for segment or
account filters instead of allocating targets.

The SQL files ship inside the package, in `src/pharma_sales_bi/sql/`.

## SQL features used

`FILTER` aggregates for current vs prior year in one pass, `GROUPING SETS` for region + UK totals,
`LAG(…, 12)` for year-on-year growth, a rolling 3-month window frame, `RANK` and `ROW_NUMBER` partitioned
by region, and `CHECK`, `UNIQUE` and foreign-key constraints on load.

## Dashboard

The HTML file embeds plotly.js and the 1,380 `v_account_month` rows as JSON, so it opens offline from a
single file. Filters re-aggregate those additive rows in JavaScript using the same definitions as the SQL
views (the London figures in the dashboard match `v_kpi_region_ytd` exactly). Clicking an account row drills
the whole page down to that hospital.

## Simulation

Per account and month: eligible pool grows 0.4% a month; the class starts patients at a segment-specific
rate and loses 2% a month; Bronquara wins a share of the class's new starts and loses 1.8% of its active
patients a month. Planted patterns: competitor entry in London from April 2026; a protocol inclusion at one
North East & Yorkshire specialist centre from February 2026; a persistence problem at one South West
specialist centre from June 2026; over-calling with low conversion in the Midlands.
