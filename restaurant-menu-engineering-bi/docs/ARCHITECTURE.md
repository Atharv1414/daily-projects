# Architecture

## Data flow

```mermaid
flowchart LR
    G[data_generator.py<br/>seeded EPOS exports] --> R[(data/raw/*.csv)]
    R --> S[01_staging.sql<br/>typed load · de-dupe<br/>quarantine · drop voids]
    S --> D[02_dimensions.sql<br/>dim_date · dim_site<br/>dim_menu_item SCD2<br/>dim_channel · dim_daypart]
    D --> F[03_facts.sql<br/>fact_sales_line · fact_check<br/>fact_labour_day]
    F --> M[04_marts.sql<br/>v_sales · v_site_month_kpis<br/>v_menu_engineering · v_channel_margin<br/>v_daypart_heatmap · v_price_review_impact]
    F --> Q[05_quality.sql<br/>dq_results]
    M --> L[semantic.py<br/>governed metrics]
    L --> O[CLI · PNG charts · HTML dashboard]
    M --> O
```

## Star schema

| Table | Grain | Keys | Notes |
|---|---|---|---|
| `fact_sales_line` | one menu item on one bill | `date_key`, `site_key`, `item_sk`, `channel`, `daypart` | net sales, food cost, commission, contribution, comp value |
| `fact_check` | one bill | `date_key`, `site_key`, `channel`, `daypart` | covers live here, never on lines |
| `fact_labour_day` | one site, one trading day | `date_key`, `site_key` | rota hours and wage cost |
| `dim_menu_item` | one version of one menu item | `item_sk` (surrogate), `item_code` (natural) | SCD Type 2: `valid_from`, `valid_to`, `is_current`, `version` |
| `dim_date` | one calendar day | `date_key` (yyyymmdd) | weekday, ISO week, month, quarter, October fiscal year |
| `dim_site`, `dim_channel`, `dim_daypart` | one row each | natural keys | channel holds the aggregator commission rate; daypart holds hour bands |

## Design decisions

**Three fact grains, joined by drilling across.** Covers belong to a bill and labour belongs to a site-day. Putting
either on the line fact would multiply it by the number of items on the bill. `v_site_month_kpis` aggregates each fact
to site-month first and only then joins, so spend per head and labour % are correct by construction. A test checks
that the covers in the view equal the covers in the raw export.

**SCD Type 2 for menu prices and recipe costs.** The spring menu (6 April 2026) changed ten prices and many recipe
costs. Costing a January sale at the April recipe cost would overstate food cost for the whole winter. The fact joins
to the item version whose `valid_from`-`valid_to` range contains the sale date. Data-quality checks prove versions never
overlap and every item has exactly one current row.

**Validate before you trust.** Staging removes re-exported duplicate lines (`QUALIFY row_number() = 1`), excludes voids
and moves lines that cannot be costed (an old till button, `XX99`) to `quarantine_check_lines` with a reason. The till
price is compared with the price list on every line (`price_mismatch`).

**Menu engineering is compared within a category.** A £3 coffee should not be judged against a £31 steak. Thresholds
are computed with window functions partitioned by quarter, site and category. `GROUPING SETS` produces per-site and
"All sites" rows in one pass. A Python reference implementation (`classify`) is tested against every SQL row.

**Contribution, not gross profit, drives the matrix.** Contribution is net sales minus food cost minus aggregator
commission, so an item that sells mostly on delivery is not flattered. Comps lower contribution because the food was
still made.

**A governed metrics layer.** `semantic.py` defines each metric once (for example `gp_pct` is
`1 - sum(food_cost) / sum(net_sales)`, a ratio of sums and never an average of ratios). Metric and dimension names
are checked against an allow-list and filter values are bound as parameters, so a filter can never inject SQL.

**Price-review evaluation with a control.** Sales rise from Q1 into Q2 anyway, so "units went up after the price rise"
proves nothing. `v_price_review_impact` compares each repriced item's change with the change for the unrepriced items
in the same category over the same 13 weeks before and after.

## Limitations

- The price-review control uses unrepriced items in the same category. Customers who switch away from a repriced item
  often choose one of those, which flatters the control and makes price rises look slightly worse than they are.
- Contribution ignores packaging for delivery and card fees. Both would be extra columns on `fact_sales_line`.
- Labour is a site-day total. Real rotas would allow labour by daypart, which would make the heatmap actionable.
- The data is synthetic. Effect sizes come from the generator's assumptions, not from a real restaurant.
