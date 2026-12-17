# KPI definitions and data dictionary

All money is in pounds **excluding 20% VAT**, which is how UK hospitality reports margin. Menu prices on the till
include VAT, so `net = gross / 1.2`.

## KPIs

| KPI | Definition | Source | Typical target |
|---|---|---|---|
| Net sales | sum of `qty x till price / 1.2`; comped items count as £0 | `fact_sales_line` | - |
| Food cost % | food cost / net sales; food cost = `qty x recipe cost` valid on the day of sale | `fact_sales_line` + SCD2 `dim_menu_item` | 28-32% |
| Gross profit % (GP%) | 1 - food cost / net sales | `fact_sales_line` | 68-72% |
| Contribution | net sales - food cost - aggregator commission | `fact_sales_line` | - |
| Contribution % | contribution / net sales | `fact_sales_line` | - |
| Labour % | wage cost / net sales | `fact_labour_day`, `fact_sales_line` | <= 30% |
| Prime cost % | (food cost + wage cost) / net sales | both | <= 65% |
| Spend per head | dine-in net sales / dine-in covers | `fact_check` | - |
| Covers per seat per day | dine-in covers / (seats x trading days) | `fact_check`, `dim_site` | - |
| Sales per labour hour | net sales / labour hours | both | - |
| Comp % | comp value / (net sales + comp value); comp value = menu price ex VAT of items given free | `fact_sales_line` | < 1.5% |
| Menu mix % | an item's units / all units in its category, for one quarter and site | `v_menu_engineering` | - |
| Popularity threshold | 0.7 / number of items in the category | `v_menu_engineering` | - |
| CM threshold | category contribution / category units (unit-weighted average) | `v_menu_engineering` | - |

## Menu-engineering classes

| Class | Menu mix vs threshold | CM per unit vs threshold | Action |
|---|---|---|---|
| Star | at or above | at or above | keep and feature |
| Plowhorse | at or above | below | re-engineer recipe cost or test a small price rise |
| Puzzle | below | at or above | reposition, upsell or rename |
| Dog | below | below | replace or remove |

## Raw exports (`data/raw/`, generated)

| File | Columns |
|---|---|
| `sites.csv` | `site_code`, `site_name`, `town`, `seats`, `opened_on` |
| `menu_price_list.csv` | `item_code`, `item_name`, `category`, `price_inc_vat`, `recipe_cost`, `effective_from` |
| `checks.csv` | `check_id`, `site_code`, `opened_at`, `channel` (`DINE_IN`, `TAKEAWAY`, `DELIVERY`), `covers` |
| `check_lines.csv` | `line_id`, `check_id`, `item_code`, `qty`, `unit_price_inc_vat`, `is_comp`, `line_status` (`OK`, `VOID`) |
| `labour_daily.csv` | `site_code`, `business_date`, `labour_hours`, `labour_cost` |

## Planted data faults

| Fault | Rate | Handling |
|---|---|---|
| Re-exported duplicate lines | 0.3% | removed in `stg_check_lines` |
| Voided lines | 1.5% | excluded from `stg_valid_lines` |
| Unknown item code `XX99` (old till button) | 0.08% | `quarantine_check_lines`, reason recorded |
| Comped items (price £0) | 1.2% | kept; cost counted, `comp_value` recorded |
