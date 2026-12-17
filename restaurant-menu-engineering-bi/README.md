# 🍽 Restaurant Group Menu Engineering BI

[![CI](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml/badge.svg)](https://github.com/Atharv1414/daily-projects/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![DuckDB](https://img.shields.io/badge/DuckDB-star%20schema-yellow)
![Plotly](https://img.shields.io/badge/Plotly-dashboard-3f4f75)
![Tests](https://img.shields.io/badge/tests-38%20passing-brightgreen)

**Role focus:** BI Developer · **Stack:** Python, DuckDB SQL (SCD Type 2, window functions, `GROUPING SETS`, `QUALIFY`), pandas, Plotly, matplotlib, pytest

## 🧩 Business problem

**Saltmarsh Kitchen Group** (invented) runs five seafood restaurants in Kent and turns over £7.9m a year excluding VAT. The operations director has three questions the till reports cannot answer. Which dishes earn their place on the menu? Did the spring price rises actually make money, or did they just push guests to cheaper dishes? And is delivery growth worth it once the aggregator has taken its 30%? This project turns a year of till exports (102k bills, 720k item lines, with the duplicates, voids and dead till buttons a real export has) into a costed star schema, a governed metrics layer, a Kasavana & Smith **menu-engineering matrix** for every site and quarter, and an interactive dashboard.

## 🎯 Skills demonstrated

- **Dimensional modelling:** three facts at three grains (line, bill, site-day) with conformed dimensions, joined by drilling across so covers and labour are never double counted
- **Slowly changing dimensions:** SCD Type 2 menu items, so each sale is costed at the recipe cost valid on the day it was sold
- **Advanced SQL:** window functions for thresholds and ranks, `GROUPING SETS` for per-site and group totals in one pass, `QUALIFY` de-duplication, point-in-time range joins, `FILTER` aggregates
- **KPI definition and a semantic layer:** GP%, contribution, labour %, prime cost, spend per head, each defined once ([KPI definitions](docs/KPI_DEFINITIONS.md)) and served by name through a parameterised metrics API
- **Data quality:** staging, quarantine with reasons, reconciliation of facts to source, DQ checks that fail the build
- **Dashboard design and business storytelling:** standalone Plotly dashboard with filters and a table view, briefing charts and costed recommendations

## ✨ Features

- **Seeded EPOS generator:** five sites, 33 menu items, a spring price review, weekday and seasonal demand, coastal summer peaks, dine-in, click & collect and aggregator delivery. Same seed, same bytes.
- **Staging with quarantine:** de-duplicates re-exported lines, drops voids, quarantines unknown item codes with a reason, flags till prices that disagree with the price list.
- **Star schema in DuckDB:** `fact_sales_line`, `fact_check`, `fact_labour_day`; `dim_menu_item` (SCD2), `dim_date` (with October fiscal year), `dim_site`, `dim_channel`, `dim_daypart`.
- **Menu-engineering matrix:** Stars, Plowhorses, Puzzles and Dogs per category, per quarter, per site and for the group, with plain-English actions.
- **Price-review evaluation:** each repriced item compared against its unrepriced category peers over the same 13 weeks, so seasonality does not masquerade as success.
- **Governed metrics layer:** `menu-bi metric net_sales cm_pct --by channel daypart --where site="Saltmarsh Margate"`; names are allow-listed, values are bound parameters.
- **Outputs:** CLI tables, four PNG briefing charts and a standalone HTML dashboard (KPI tiles, site trend with legend filtering, matrix with a site x category drop-down, channel economics, weekday x daypart heatmap, matrix table).

## 🏛 Architecture

```mermaid
flowchart LR
    G[Seeded generator] --> R[(Raw CSV exports)]
    R --> S[Staging<br/>de-dupe · voids · quarantine]
    S --> D[Dimensions<br/>menu item SCD2 · date · site<br/>channel · daypart]
    D --> F[(fact_sales_line<br/>fact_check<br/>fact_labour_day)]
    F --> M[Marts<br/>site KPIs · menu engineering<br/>channel margin · price review]
    F --> Q[DQ checks]
    M --> L{Semantic layer}
    L --> O[CLI · charts · dashboard]
```

Design decisions, the star schema and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). The SQL lives in [`sql/`](sql/), one file per layer.

## 🚀 Quick start

```bash
git clone https://github.com/Atharv1414/daily-projects.git && cd daily-projects/restaurant-menu-engineering-bi && pip install -e .
menu-bi build        # generates data/raw (seed 42), builds reports/menu_bi.duckdb, runs DQ checks
menu-bi matrix --category Mains
menu-bi dashboard    # writes reports/dashboard.html: open it in any browser
```

## 📟 Example output

Captured from a real run (`menu-bi build`, `menu-bi kpis`, `menu-bi matrix --category Mains`, `menu-bi metric ...`):

```text
built reports/menu_bi.duckdb
  dim_date                       365
  dim_site                         5
  dim_menu_item                   59
  dim_channel                      3
  fact_sales_line            708,270
  fact_check                 102,423
  fact_labour_day              1,825
  quarantine_check_lines         567
data-quality checks:
  [PASS] every valid line lands in fact_sales_line: 0
  [PASS] line_id is unique in fact_sales_line: 0
  [PASS] menu item versions do not overlap: 0
  [PASS] exactly one current version per menu item: 0
  [PASS] every site has labour on every trading day: 0
  [WARN] till price differs from price list: 0
  [WARN] lines quarantined: 567
  [INFO] duplicate lines removed: 2,159
  [INFO] voided lines excluded: 10,991

                site  net_sales  gp_pct  labour_pct  prime_cost_pct  spend_per_head  sales_per_labour_hour
Saltmarsh Canterbury  1908090.0   0.667       0.279           0.612           28.15                   48.1
Saltmarsh Whitstable  1742238.0   0.668       0.296           0.628           28.08                   45.3
 Saltmarsh Maidstone  1579680.0   0.668       0.369           0.701           28.14                   36.3
   Saltmarsh Margate  1367994.0   0.665       0.303           0.638           28.24                   44.3
 Saltmarsh Rochester  1310303.0   0.667       0.315           0.648           28.07                   42.5

Menu engineering - All sites, 2026-Q3

category                item_name   units  menu_mix_pct  cm_per_unit  total_cm menu_class
   Mains             Fish & Chips 22162.0        0.2698         9.60 212826.83       Star
   Mains         Saltmarsh Burger 17454.0        0.2125         7.71 134547.02  Plowhorse
   Mains         Seafood Linguine  8474.0        0.1032        10.33  87528.65       Star
   Mains          Chicken Supreme  7832.0        0.0953         9.56  74837.45       Star
   Mains   Dry-aged Sirloin Steak  6497.0        0.0791        11.32  73552.34       Star
   Mains         Pan-roasted Hake  5504.0        0.0670         8.90  48978.80        Dog
   Mains    Wild Mushroom Risotto  5042.0        0.0614         9.54  48106.81     Puzzle
   Mains            Moules Frites  3873.0        0.0471         9.94  38487.30     Puzzle
   Mains              Vegan Curry  3316.0        0.0404         8.94  29630.75        Dog
   Mains Lobster Thermidor (half)  1995.0        0.0243        10.14  20236.50     Puzzle

* Stars - keep and feature: protect the recipe and the price point: Fish & Chips (Mains), Seafood Linguine (Mains), Chicken Supreme (Mains)
* Plowhorses - re-engineer: trim recipe cost or test a small price rise: Saltmarsh Burger (Mains)
* Puzzles - reposition: better menu placement, staff upsell or a rename: Wild Mushroom Risotto (Mains), Moules Frites (Mains), Lobster Thermidor (half) (Mains)
* Dogs - replace or remove at the next menu change: Pan-roasted Hake (Mains), Vegan Curry (Mains)

$ menu-bi metric net_sales cm_pct avg_check --by channel
              channel  net_sales cm_pct avg_check
      Click & collect   £359,796  65.1%       £41
Delivery (aggregator)   £688,450  35.2%       £41
              Dine-in £6,860,059  66.9%       £91
```

### Charts (generated by `menu-bi charts`)

![Menu engineering matrix for mains](docs/menu_matrix_mains.png)

![Monthly sales and labour percentage by site](docs/monthly_kpis.png)

![Where each pound of net sales goes, by channel](docs/channel_margin.png)

![Spring price review impact](docs/price_review_impact.png)

## 💡 Key insights

1. **Maidstone's rota costs about £109k a year.** Its labour runs at **36.9%** of net sales against a 30% target and a group average of 31.1%, with £36.30 of sales per labour hour against £48.10 at Canterbury. Its GP% is the same as every other site, so the problem is the rota, not the menu.
2. **A delivery order earns £13.80; a dine-in bill earns £60.81.** Delivery is 8.7% of net sales but keeps only **35% contribution** against 67% for dine-in, because the aggregator takes £207k a year in commission. Click & collect keeps 65% on the same food, so moving delivery customers to collect is worth more than growing delivery.
3. **Most of the spring price rises lost money.** Against their category trend, **7 of the 9 price rises earned less contribution than expected** over the 13 weeks after 6 April, a net **-£11.3k** across all repriced items. The sirloin steak (+7%) lost the most (-£7.1k; units -15% against other mains). The one price *cut*, hake (-7%), lifted units 23% against its category and added £3.4k.
4. **The Saltmarsh Burger is the biggest Plowhorse on the menu.** It sells 17,454 a quarter (21% of mains) but contributes £7.71 a unit against a £9.36 mains average. Closing that £1.65 gap through recipe cost or price is worth about **£29k a quarter**.
5. **Friday dinner is 3.6x Monday lunch.** Average net sales per site are £3,698 on a Friday evening against £1,025 on a Monday lunchtime. Combined with insight 1, that is where rota changes should start.

## 🧰 Usage

| Command | What it does |
|---|---|
| `menu-bi generate [--seed 42]` | Write the five raw CSV exports to `data/raw/` |
| `menu-bi build` | Load, stage, model and quality-check into `reports/menu_bi.duckdb` (generates data if missing) |
| `menu-bi kpis` | Site P&L KPIs for the year |
| `menu-bi matrix [--quarter 2026-Q3] [--site "Saltmarsh Margate"] [--category Mains]` | Menu-engineering matrix and actions |
| `menu-bi metric <metrics...> [--by dims...] [--where dim=value ...]` | Query the semantic layer |
| `menu-bi metrics` | List governed metric definitions |
| `menu-bi channels` | Channel margin economics |
| `menu-bi price-review` | Impact of the spring price review against category controls |
| `menu-bi charts [--out docs]` | Render the PNG briefing charts |
| `menu-bi dashboard [--out reports/dashboard.html]` | Write the standalone interactive dashboard |

Metrics: `net_sales`, `gross_sales`, `units`, `food_cost`, `gross_profit`, `gp_pct`, `commission`, `contribution`, `cm_pct`, `comp_value`, `checks`, `avg_check`. Dimensions: `site`, `month`, `quarter`, `week`, `weekday`, `category`, `item`, `channel`, `daypart`.

## 📁 Project structure

```text
restaurant-menu-engineering-bi/
├── src/restaurant_menu_engineering_bi/
│   ├── __init__.py            # package docstring and version
│   ├── __main__.py            # python -m entry point
│   ├── cli.py                 # menu-bi command-line interface
│   ├── data_generator.py      # seeded synthetic EPOS exports with planted faults
│   ├── warehouse.py           # runs the SQL layers and enforces DQ checks
│   ├── semantic.py            # governed metrics layer
│   ├── menu_engineering.py    # Kasavana & Smith classes and recommendations
│   ├── charts.py              # matplotlib PNG briefing charts
│   └── dashboard.py           # standalone Plotly HTML dashboard
├── sql/
│   ├── 01_staging.sql         # typed load, de-dupe, quarantine
│   ├── 02_dimensions.sql      # date, site, SCD2 menu item, channel, daypart
│   ├── 03_facts.sql           # line, bill and labour facts
│   ├── 04_marts.sql           # reporting views
│   └── 05_quality.sql         # data-quality checks
├── tests/                     # 38 pytest tests, 97% coverage
├── docs/
│   ├── ARCHITECTURE.md        # schema, design decisions, limitations
│   ├── KPI_DEFINITIONS.md     # KPI formulas, data dictionary, planted faults
│   └── *.png                  # briefing charts
├── pyproject.toml
├── LICENSE
└── README.md
```

## 🛠 Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest                 # 38 tests on a small seeded warehouse, with coverage report
```

Tests cover the generator's determinism and planted faults, staging and quarantine, reconciliation of net sales to the raw lines, the SCD2 point-in-time cost join, drill-across covers, the menu-engineering SQL against a Python reference, the semantic layer (including an injection attempt), the charts, the dashboard and the CLI end to end.

## 📄 License

MIT. See [LICENSE](LICENSE). All data is synthetic and the business is invented.
