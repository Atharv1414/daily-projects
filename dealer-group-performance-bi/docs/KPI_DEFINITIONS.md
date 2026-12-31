# KPI definitions

Every KPI is computed in SQL in [`sql/views.sql`](../src/dealer_group_performance_bi/sql/views.sql). Ratios are always computed as a ratio of sums
(for example total hours sold / total hours clocked), never as an average of monthly ratios, so a site total
and a group total are consistent with the rows under them.

| KPI | Definition | View | Why it matters |
|---|---|---|---|
| Units sold | Vehicles with a sold date in 2026 | `v_vehicle_sale` | Volume, and the basis of manufacturer bonuses |
| Target attainment | Units sold / unit target, by site, month and new/used | `v_site_month_sales` | Shows which sites are behind plan, and in which months |
| Front-end gross | Sale price − purchase cost − preparation cost | `v_vehicle_sale` | Margin made on the car itself |
| Back-end gross | Finance commission + add-on gross (paint protection, GAP and similar) | `v_vehicle_sale` | Margin made around the car; about 18% of total gross in this data |
| Total gross per unit (GPU) | (Front-end + back-end gross) / units | `v_vehicle_sale` | The standard dealer measure of deal quality |
| Finance penetration | Cars sold on finance / cars sold | `v_site_month_sales` | Biggest lever on back-end gross |
| Days to sell | Sold date − stock-in date | `v_vehicle_sale` | How fast stock turns |
| Used stock age band | Days in stock at a week end: 0-29, 30-59, 60-89, 90+ | `v_used_stock_weekly` | Aged stock costs money and loses margin to price cuts |
| Used stock over 90 days | Share of used cars in stock 90+ days, averaged over 2026 week ends | `v_site_scorecard` | The headline stock-health measure |
| Efficiency | Hours sold / hours clocked on jobs | `v_tech_month` | Below 100% means jobs take longer than the time charged |
| Utilisation | Hours clocked on jobs / hours attended | `v_tech_month` | How much of the paid day is spent on customer work |
| Productivity | Hours sold / hours attended (= efficiency × utilisation) | `v_tech_month` | Sold hours per paid hour |
| Aftersales gross | Labour sales − technician cost (£30 per attended hour) + parts gross | `v_site_month_aftersales` | Profit from the workshop and parts counter |
| Overhead absorption | Aftersales gross / site overheads | `v_site_month_aftersales` | Share of fixed cost covered before a single car is sold |

## Grain of each table

| Table | Grain | Type |
|---|---|---|
| `fact_vehicle_stock` | one vehicle | accumulating snapshot (stock-in, then sale) |
| `v_used_stock_weekly` | one used vehicle in stock at one Sunday | periodic snapshot, derived in SQL |
| `fact_workshop_job` | one workshop job | transaction fact |
| `fact_tech_attendance` | one technician, one month | periodic snapshot |
| `fact_unit_target` | one site, one month, new or used | plan fact |
