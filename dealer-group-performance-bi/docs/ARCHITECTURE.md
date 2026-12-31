# Architecture

```mermaid
flowchart LR
    G[data_generator.py<br/>seeded synthetic data] --> W[warehouse.py<br/>DuckDB load]
    S[sql/schema.sql<br/>dims + facts] --> W
    V[sql/views.sql<br/>KPI views] --> W
    W --> K[kpis.py<br/>read-only queries]
    K --> C[charts.py<br/>PNG charts]
    K --> D[dashboard.py<br/>standalone HTML]
    K --> R[cli.py report<br/>scorecard]
```

## Design choices

- **One row per vehicle, not one row per event.** A car moves through stock-in and sale, so the vehicle table is an
  accumulating snapshot. The weekly stock position is then derived with a range join against Sunday dates from
  `dim_date`, instead of storing a second copy of the stock. One source of truth, and the snapshot cannot drift.
- **KPIs live in SQL views.** The dashboard, charts, report and tests all read the same views, so a definition
  changes in one place. Ratios are ratio-of-sums, so the group row in the scorecard (built with `GROUPING SETS`)
  agrees with the sites.
- **Three workshop measures, kept apart.** Efficiency, utilisation and productivity answer different questions
  (are we fast, are we busy, are we earning). `test_productivity_is_efficiency_times_utilisation` holds the identity.
- **The dashboard is one offline file.** Data is pre-aggregated by site and month and embedded as JSON with
  Plotly.js, so it opens with no server and no network. The site filter and drill-down tables run in the browser.
- **In-memory by default.** The warehouse builds in about two seconds, so tests and the CLI build it fresh; pass
  `--db` to keep a DuckDB file for ad-hoc SQL.

## Limitations

- Stock intake starts in October 2025, so few cars can be over 90 days old in early January. The 90+ day share is
  understated at the start of the year (2.9% in January, 4.5% to 7.6% in later months).
- The stock snapshot is weekly, so the latest position is Sunday 27 December 2026, not 31 December.
- Technician cost is a flat £30 per attended hour, and overheads are a flat monthly figure per site.
- New cars are modelled from the sale backwards (stock-in a few days to weeks before), so new-car stock ageing
  is not analysed.
- Price cuts follow one fixed policy (3% at 45, 60, 75 and 90 days); real dealers price against market data.
