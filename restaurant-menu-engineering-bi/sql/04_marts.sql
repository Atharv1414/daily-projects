-- 04_marts.sql
-- Reporting views consumed by the semantic layer, the CLI, the charts and the dashboard.

-- Wide, line-grain view used by the semantic layer.
CREATE OR REPLACE VIEW v_sales AS
SELECT f.*,
       d.calendar_date, d.weekday_name, d.weekday_num, d.week_start, d.year_month,
       d.year_quarter, d.fiscal_year,
       s.site_code, s.site_name,
       m.item_code, m.item_name, m.category,
       ch.channel_name
FROM fact_sales_line AS f
JOIN dim_date      AS d  USING (date_key)
JOIN dim_site      AS s  USING (site_key)
JOIN dim_menu_item AS m  USING (item_sk)
JOIN dim_channel   AS ch ON ch.channel_code = f.channel;

-- Site x month P&L KPIs. Sales and covers come from different fact grains and labour from a
-- third, so each is aggregated to site-month first and then joined (drill-across).
CREATE OR REPLACE VIEW v_site_month_kpis AS
WITH sales AS (
    SELECT site_key, year_month, sum(net_sales) AS net_sales, sum(food_cost) AS food_cost,
           sum(commission) AS commission, sum(comp_value) AS comp_value
    FROM fact_sales_line JOIN dim_date USING (date_key) GROUP BY ALL
), checks AS (
    SELECT site_key, year_month,
           sum(covers) FILTER (WHERE channel = 'DINE_IN')    AS dine_in_covers,
           sum(net_sales) FILTER (WHERE channel = 'DINE_IN') AS dine_in_sales,
           count(*)                                          AS checks
    FROM fact_check JOIN dim_date USING (date_key) GROUP BY ALL
), labour AS (
    SELECT site_key, year_month, sum(labour_hours) AS labour_hours, sum(labour_cost) AS labour_cost,
           count(*) AS trading_days
    FROM fact_labour_day JOIN dim_date USING (date_key) GROUP BY ALL
)
SELECT s.site_code, s.site_name, sa.year_month,
       round(sa.net_sales, 2)                                          AS net_sales,
       round(sa.food_cost, 2)                                          AS food_cost,
       round(1 - sa.food_cost / sa.net_sales, 4)                       AS gp_pct,
       ch.checks,
       ch.dine_in_covers,
       round(ch.dine_in_sales, 2)                                      AS dine_in_sales,
       round(ch.dine_in_sales / ch.dine_in_covers, 2)                  AS spend_per_head,
       round(ch.dine_in_covers / (s.seats * lb.trading_days), 3)       AS covers_per_seat_day,
       lb.labour_hours,
       round(lb.labour_cost, 2)                                        AS labour_cost,
       round(lb.labour_cost / sa.net_sales, 4)                         AS labour_pct,
       round((sa.food_cost + lb.labour_cost) / sa.net_sales, 4)        AS prime_cost_pct,
       round(sa.net_sales / lb.labour_hours, 2)                        AS sales_per_labour_hour,
       round(sa.comp_value / (sa.net_sales + sa.comp_value), 4)        AS comp_pct
FROM sales AS sa
JOIN checks AS ch USING (site_key, year_month)
JOIN labour AS lb USING (site_key, year_month)
JOIN dim_site AS s USING (site_key);

-- Kasavana & Smith menu engineering, per quarter, per site and for the whole group
-- (GROUPING SETS), compared within each menu category (mains against mains).
CREATE OR REPLACE VIEW v_menu_engineering AS
WITH item_period AS (
    SELECT year_quarter,
           coalesce(site_name, 'All sites')    AS site_name,
           category, item_code, item_name,
           sum(qty)                            AS units,
           sum(net_sales)                      AS net_sales,
           sum(contribution)                   AS total_cm
    FROM v_sales
    GROUP BY GROUPING SETS ((year_quarter, site_name, category, item_code, item_name),
                            (year_quarter, category, item_code, item_name))
), scored AS (
    SELECT *,
           total_cm / units                                                       AS cm_per_unit,
           units / sum(units) OVER p                                              AS menu_mix_pct,
           count(*) OVER p                                                        AS items_in_category,
           0.7 / count(*) OVER p                                                  AS popularity_threshold,
           sum(total_cm) OVER p / sum(units) OVER p                               AS avg_cm_threshold,
           rank() OVER (PARTITION BY year_quarter, site_name, category ORDER BY total_cm DESC) AS cm_rank
    FROM item_period
    WINDOW p AS (PARTITION BY year_quarter, site_name, category)
)
SELECT year_quarter, site_name, category, item_code, item_name, units,
       round(net_sales, 2)            AS net_sales,
       round(total_cm, 2)             AS total_cm,
       round(cm_per_unit, 2)          AS cm_per_unit,
       round(menu_mix_pct, 4)         AS menu_mix_pct,
       round(popularity_threshold, 4) AS popularity_threshold,
       round(avg_cm_threshold, 2)     AS avg_cm_threshold,
       items_in_category,
       cm_rank,
       CASE
           WHEN menu_mix_pct >= popularity_threshold AND cm_per_unit >= avg_cm_threshold THEN 'Star'
           WHEN menu_mix_pct >= popularity_threshold THEN 'Plowhorse'
           WHEN cm_per_unit >= avg_cm_threshold THEN 'Puzzle'
           ELSE 'Dog'
       END AS menu_class
FROM scored;

-- Channel economics: what an aggregator order really earns.
CREATE OR REPLACE VIEW v_channel_margin AS
WITH lines AS (
    SELECT channel, sum(net_sales) AS net_sales, sum(food_cost) AS food_cost,
           sum(commission) AS commission, sum(contribution) AS contribution
    FROM fact_sales_line GROUP BY channel
), checks AS (
    SELECT channel, count(*) AS checks FROM fact_check GROUP BY channel
)
SELECT ch.channel_code AS channel, ch.channel_name,
       c.checks,
       round(l.net_sales, 2)                       AS net_sales,
       round(l.net_sales / sum(l.net_sales) OVER (), 4) AS sales_share,
       round(l.net_sales / c.checks, 2)            AS avg_check_net,
       round(l.food_cost / l.net_sales, 4)         AS food_cost_pct,
       round(l.commission / l.net_sales, 4)        AS commission_pct,
       round(l.contribution / l.net_sales, 4)      AS cm_pct,
       round(l.contribution / c.checks, 2)         AS cm_per_check
FROM lines AS l
JOIN checks AS c USING (channel)
JOIN dim_channel AS ch ON ch.channel_code = l.channel;

-- Average net sales per trading day by weekday and daypart (a staffing heatmap).
CREATE OR REPLACE VIEW v_daypart_heatmap AS
SELECT d.weekday_num, d.weekday_name, f.daypart,
       round(sum(f.net_sales) / count(DISTINCT (f.date_key, f.site_key)), 2) AS avg_net_sales_per_site_day
FROM fact_check AS f
JOIN dim_date AS d USING (date_key)
GROUP BY ALL;

-- Did the spring price review pay off? Each repriced item is compared before and after the
-- review against the unrepriced items in the same category, which absorbs the seasonal swing.
CREATE OR REPLACE VIEW v_price_review_impact AS
WITH review AS (
    SELECT min(valid_from) AS review_date FROM dim_menu_item WHERE version = 2
), daily AS (
    SELECT v.item_code, v.item_name, v.category,
           v.calendar_date >= r.review_date AS is_after,
           sum(v.qty) AS units, sum(v.contribution) AS cm
    FROM v_sales AS v, review AS r
    WHERE v.calendar_date BETWEEN r.review_date - INTERVAL 91 DAY AND r.review_date + INTERVAL 90 DAY
    GROUP BY ALL
), repriced AS (
    SELECT item_code,
           max(price_inc_vat) FILTER (WHERE version = 1) AS old_price,
           max(price_inc_vat) FILTER (WHERE version = 2) AS new_price
    FROM dim_menu_item GROUP BY item_code
), item_change AS (
    SELECT d.item_code, d.item_name, d.category, r.old_price, r.new_price,
           sum(units) FILTER (WHERE NOT is_after) AS units_before,
           sum(units) FILTER (WHERE is_after)     AS units_after,
           sum(cm) FILTER (WHERE NOT is_after)    AS cm_before,
           sum(cm) FILTER (WHERE is_after)        AS cm_after
    FROM daily AS d JOIN repriced AS r USING (item_code)
    GROUP BY ALL
), control AS (
    SELECT category,
           sum(units_after) / sum(units_before) AS control_units_ratio
    FROM item_change WHERE new_price IS NULL OR new_price = old_price
    GROUP BY category
)
SELECT i.item_code, i.item_name, i.category, i.old_price, i.new_price,
       round(i.new_price / i.old_price - 1, 4)                                  AS price_change_pct,
       i.units_before, i.units_after,
       round(i.units_after / i.units_before - 1, 4)                             AS units_change_pct,
       round(i.units_after / i.units_before / c.control_units_ratio - 1, 4)     AS units_change_vs_category,
       round(i.cm_before, 2)                                                    AS cm_before,
       round(i.cm_after, 2)                                                     AS cm_after,
       round(i.cm_after - i.cm_before * c.control_units_ratio, 2)               AS cm_uplift_vs_expected
FROM item_change AS i
JOIN control AS c USING (category)
WHERE i.new_price IS NOT NULL AND i.new_price <> i.old_price
ORDER BY cm_uplift_vs_expected DESC;
