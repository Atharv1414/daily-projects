# 🚗 Dealer Group Performance BI

[![tests](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![DuckDB](https://img.shields.io/badge/DuckDB-star%20schema-yellow)
![Plotly](https://img.shields.io/badge/Plotly-dashboard-3f4f75)

## Business problem

Northvale Motor Group, a fictional five-site car dealer group in Yorkshire, runs each site on separate reports from
its sales system and its workshop system. The board wants one view of the year: are sites selling to target, how
much profit each car really makes once finance and add-ons are counted, which sites are sitting on aged used cars,
and whether each workshop earns enough to cover the site's fixed costs. This project builds a DuckDB star schema
over a year of sales, used stock and workshop jobs, defines the dealer KPIs in SQL views, and publishes a
filterable offline HTML dashboard with drill-down to the cars and technicians behind each number.

**All data is synthetic.** The group, its figures, the vehicle makes and the people are invented by a seeded
generator; town names are used only as site labels.

## 🎯 Skills demonstrated

- **Dimensional modelling:** accumulating snapshot (vehicle), transaction fact (workshop job), periodic snapshots
  (technician month, weekly stock), plan fact (targets), conformed site and date dimensions
- **Advanced SQL:** a weekly stock snapshot derived with a range join, `GROUPING SETS` for site + group totals,
  `FILTER` aggregates, window functions for ranking and shares
- **KPI definition:** gross per unit, finance penetration, stock ageing, efficiency / utilisation / productivity,
  overhead absorption, documented in [docs/KPI_DEFINITIONS.md](docs/KPI_DEFINITIONS.md)
- **Dashboard design:** a single offline HTML file with a site filter, KPI tiles, linked charts and drill-down tables
- **Data testing:** 26 pytest tests that reconcile the SQL snapshot with a Python recount, check totals add up and
  confirm the planted business patterns are found (99% coverage)
- **Turning numbers into recommendations** for a sales director and an aftersales manager

## Features

- Seeded generator: 5,856 vehicles, 26,028 workshop jobs, 30 technicians, monthly targets, UK plate-month peaks
- DuckDB schema with keys and `CHECK` constraints, and six documented reporting views
- `dealer-bi report`: year scorecard per site plus a group row
- Four PNG charts for the monthly pack
- Interactive dashboard: pick a site to refilter every tile and chart and open its aged-stock list and technician league

## Architecture

```mermaid
flowchart LR
    G[Seeded generator] --> F[(DuckDB facts + dims<br/>sql/schema.sql)]
    F --> V[KPI views<br/>sql/views.sql]
    V --> R[CLI scorecard]
    V --> C[PNG charts]
    V --> D[Offline HTML dashboard<br/>filters + drill-down]
```

| Table | Grain |
|---|---|
| `fact_vehicle_stock` | one vehicle, from stock-in to sale (accumulating snapshot) |
| `fact_workshop_job` | one workshop job |
| `fact_tech_attendance` | one technician, one month |
| `fact_unit_target` | one site, month and new/used |
| `dim_site`, `dim_technician`, `dim_date` | conformed dimensions (`dim_date` is generated in SQL) |

More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/dealer-group-performance-bi && pip install -e .
dealer-bi all          # build, print the scorecard, write charts and output/dashboard.html
```

## Example output

Real output of `dealer-bi report`:

```text
Northvale Motor Group: 2026 site scorecard (fictional data)

site_name  new_units  used_units target_attainment vehicle_gross used_gpu finance_penetration  used_days_to_sell used_stock_over_90 efficiency utilisation aftersales_gross absorption
  Halifax        274         529             90.7%    £1,945,362   £2,448               39.7%               41.5               3.8%      85.0%       85.9%         £990,378      63.0%
Harrogate        385         637            101.0%    £2,247,494   £2,093               41.5%               57.6              11.8%     101.5%       85.5%       £1,247,917      76.5%
    Leeds        482         715             95.4%    £3,035,736   £2,574               43.3%               38.6               3.0%     104.9%       85.1%       £1,291,146      68.1%
Wakefield        323         596             98.2%    £2,169,141   £2,341               29.0%               39.5               3.8%     100.8%       86.0%       £1,232,794      80.3%
     York        433         660             98.0%    £2,867,648   £2,695               51.5%               37.2               2.0%     103.1%       86.1%       £1,294,278      76.0%
    Group       1897        3137             96.8%   £12,265,382   £2,436               41.5%               42.8               5.5%      99.1%       85.7%       £6,056,513      72.6%

Used cars that took 90+ days to sell: 266, gross given up vs the 0-59 day average: £592,388
```

The dashboard filtered to Halifax, with its drill-down tables:

![Dashboard](docs/dashboard.png)

| | |
|---|---|
| ![Units vs target](docs/monthly_units.png) | ![Used margin by age](docs/used_margin_by_age.png) |
| ![Stock ageing](docs/stock_ageing.png) | ![Workshop](docs/workshop_absorption.png) |

## Key insights

1. **Aged used cars are the biggest leak.** Used cars that sold inside 30 days made £2,941 total gross each; cars
   that took 90+ days made £579. The 266 cars that took 90+ days gave up about **£592k** of gross against the 0-59
   day average.
2. **Harrogate is where the aged stock sits.** On an average week 11.8% of its used stock was over 90 days old,
   against 5.5% for the group, and its cars took 57.6 days to sell against 42.8. It also has the lowest used GPU
   (£2,093). Recommendation: weekly aged-stock review at Harrogate and buy less until it is under 6%.
3. **Halifax's workshop is slow, not idle.** Utilisation is in line with the group (85.9%), but efficiency is 85.0%
   against 101-105% elsewhere, so jobs take longer than the time charged. Absorption is the group's lowest at 63.0%.
   Closing the gap to 100% would add about 1,380 sold hours (~£202k labour) and lift absorption to about 76%.
4. **Finance penetration ranges from 29.0% (Wakefield) to 51.5% (York).** Bringing Wakefield to the group's 41.5%
   is about 115 more finance deals, or roughly **£103k** of commission at its average of £897 per deal.
5. The group hit 96.8% of its unit target; Halifax (90.7%) is the only site more than 5 points behind.

## Commands

| Command | What it does |
|---|---|
| `dealer-bi build` | Build the warehouse and print row counts |
| `dealer-bi report` | Print the 2026 site scorecard |
| `dealer-bi charts --out DIR` | Write the four PNG charts to `DIR/charts` |
| `dealer-bi dashboard --out DIR` | Write `DIR/dashboard.html` (about 4.8 MB, Plotly embedded, works offline) |
| `dealer-bi all` | All of the above |
| `--seed N` / `--db FILE` | Change the generator seed / keep a DuckDB file for ad-hoc SQL (rebuilt on each run) |

## Project structure

```text
dealer-group-performance-bi/
├── src/dealer_group_performance_bi/
│   ├── data_generator.py   # seeded synthetic data with planted patterns
│   ├── warehouse.py        # DuckDB build: schema, load, views
│   ├── kpis.py             # read-only KPI and drill-down queries
│   ├── charts.py           # matplotlib PNGs
│   ├── dashboard.py        # standalone HTML dashboard
│   ├── cli.py              # dealer-bi command
│   └── sql/
│       ├── schema.sql      # dimensions and facts
│       └── views.sql       # KPI views
├── tests/                  # 26 pytest tests
├── docs/                   # KPI definitions, architecture, charts
├── pyproject.toml
└── LICENSE
```

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest
```

## License

MIT, see [LICENSE](LICENSE).
