-- 03_facts.sql
-- Three facts at three grains. Money is ex-VAT (UK menu prices include 20% VAT).

-- Grain: one menu item on one bill.
CREATE OR REPLACE TABLE fact_sales_line AS
SELECT l.line_id,
       l.check_id,
       dd.date_key,
       ds.site_key,
       mi.item_sk,
       c.channel,
       dp.daypart,
       l.qty,
       l.is_comp,
       round(l.qty * l.unit_price_inc_vat, 2)                             AS gross_sales,
       round(l.qty * l.unit_price_inc_vat / 1.2, 4)                       AS net_sales,
       round(l.qty * mi.recipe_cost, 4)                                   AS food_cost,
       round(l.qty * l.unit_price_inc_vat / 1.2 * ch.commission_rate, 4)  AS commission,
       round(l.qty * l.unit_price_inc_vat / 1.2 * (1 - ch.commission_rate)
             - l.qty * mi.recipe_cost, 4)                                 AS contribution,
       CASE WHEN l.is_comp THEN round(l.qty * mi.price_ex_vat, 4) ELSE 0 END AS comp_value,
       l.unit_price_inc_vat <> mi.price_inc_vat AND NOT l.is_comp          AS price_mismatch
FROM stg_valid_lines AS l
JOIN raw_checks      AS c  USING (check_id)
JOIN dim_date        AS dd ON dd.calendar_date = c.opened_at::DATE
JOIN dim_site        AS ds ON ds.site_code = c.site_code
JOIN dim_channel     AS ch ON ch.channel_code = c.channel
JOIN dim_daypart     AS dp ON hour(c.opened_at) >= dp.start_hour AND hour(c.opened_at) < dp.end_hour
-- point-in-time (SCD2) join: the item version valid on the day of sale
JOIN dim_menu_item   AS mi ON mi.item_code = l.item_code
                          AND c.opened_at::DATE BETWEEN mi.valid_from AND mi.valid_to;

-- Grain: one bill. Covers live here, never on lines, so they are never double counted.
CREATE OR REPLACE TABLE fact_check AS
SELECT c.check_id,
       dd.date_key,
       ds.site_key,
       c.channel,
       dp.daypart,
       c.covers,
       coalesce(s.net_sales, 0)    AS net_sales,
       coalesce(s.items, 0)        AS items
FROM raw_checks AS c
JOIN dim_date    AS dd ON dd.calendar_date = c.opened_at::DATE
JOIN dim_site    AS ds ON ds.site_code = c.site_code
JOIN dim_daypart AS dp ON hour(c.opened_at) >= dp.start_hour AND hour(c.opened_at) < dp.end_hour
LEFT JOIN (
    SELECT check_id, sum(net_sales) AS net_sales, sum(qty) AS items
    FROM fact_sales_line GROUP BY check_id
) AS s USING (check_id);

-- Grain: one site, one trading day.
CREATE OR REPLACE TABLE fact_labour_day AS
SELECT dd.date_key, ds.site_key, l.labour_hours, l.labour_cost
FROM raw_labour_daily AS l
JOIN dim_date AS dd ON dd.calendar_date = l.business_date
JOIN dim_site AS ds ON ds.site_code = l.site_code;
