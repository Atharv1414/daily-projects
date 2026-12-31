-- Reporting views. Every KPI on the dashboard is read from one of these.

-- One row per vehicle sold in the reporting year, with its three layers of gross profit.
CREATE OR REPLACE VIEW v_vehicle_sale AS
SELECT
    v.vehicle_id,
    v.registration_ref,
    v.site_id,
    s.site_name,
    v.stock_type,
    v.make,
    v.segment,
    v.stock_in_date,
    v.sold_date,
    date_trunc('month', v.sold_date)::DATE                       AS month_start,
    date_diff('day', v.stock_in_date, v.sold_date)               AS days_in_stock,
    CASE
        WHEN date_diff('day', v.stock_in_date, v.sold_date) < 30 THEN '0-29'
        WHEN date_diff('day', v.stock_in_date, v.sold_date) < 60 THEN '30-59'
        WHEN date_diff('day', v.stock_in_date, v.sold_date) < 90 THEN '60-89'
        ELSE '90+'
    END                                                          AS age_band,
    v.sale_price,
    v.sale_price - v.purchase_cost - v.prep_cost                 AS front_end_gross,
    v.finance_commission + v.addon_gross                         AS back_end_gross,
    v.sale_price - v.purchase_cost - v.prep_cost
        + v.finance_commission + v.addon_gross                   AS total_gross,
    v.finance_flag
FROM fact_vehicle_stock AS v
JOIN dim_site AS s USING (site_id)
WHERE v.sold_date IS NOT NULL
  AND year(v.sold_date) = 2026;

-- Weekly periodic snapshot of used stock, derived from the accumulating snapshot with a range join:
-- a vehicle is in stock at a week end if it arrived on or before it and was not yet sold.
CREATE OR REPLACE VIEW v_used_stock_weekly AS
WITH week_ends AS (
    SELECT date_key AS week_end
    FROM dim_date
    WHERE year = 2026 AND iso_dow = 7
)
SELECT
    w.week_end,
    v.site_id,
    s.site_name,
    v.vehicle_id,
    v.registration_ref,
    v.make,
    v.segment,
    v.purchase_cost + v.prep_cost                                AS stock_value,
    date_diff('day', v.stock_in_date, w.week_end)                AS days_in_stock,
    CASE
        WHEN date_diff('day', v.stock_in_date, w.week_end) < 30 THEN '0-29'
        WHEN date_diff('day', v.stock_in_date, w.week_end) < 60 THEN '30-59'
        WHEN date_diff('day', v.stock_in_date, w.week_end) < 90 THEN '60-89'
        ELSE '90+'
    END                                                          AS age_band
FROM week_ends AS w
JOIN fact_vehicle_stock AS v
  ON v.stock_type = 'used'
 AND v.stock_in_date <= w.week_end
 AND (v.sold_date IS NULL OR v.sold_date > w.week_end)
JOIN dim_site AS s USING (site_id);

-- Sales by site, month and stock type against target.
CREATE OR REPLACE VIEW v_site_month_sales AS
SELECT
    t.site_id,
    s.site_name,
    t.month_start,
    t.stock_type,
    count(x.vehicle_id)                                          AS units,
    t.unit_target,
    round(count(x.vehicle_id) / t.unit_target, 4)                AS target_attainment,
    coalesce(sum(x.total_gross), 0)                              AS total_gross,
    coalesce(sum(x.front_end_gross), 0)                          AS front_end_gross,
    coalesce(sum(x.back_end_gross), 0)                           AS back_end_gross,
    count(x.vehicle_id) FILTER (WHERE x.finance_flag)            AS finance_units
FROM fact_unit_target AS t
JOIN dim_site AS s USING (site_id)
LEFT JOIN v_vehicle_sale AS x
  ON x.site_id = t.site_id AND x.month_start = t.month_start AND x.stock_type = t.stock_type
GROUP BY t.site_id, s.site_name, t.month_start, t.stock_type, t.unit_target;

-- Technician month: the three workshop measures every dealer principal asks about.
--   efficiency   = hours sold / hours clocked      (how fast the work is done vs the time charged)
--   utilisation  = hours clocked / hours attended  (how much of the day is spent on jobs)
--   productivity = hours sold / hours attended     (efficiency x utilisation)
CREATE OR REPLACE VIEW v_tech_month AS
WITH jobs AS (
    SELECT technician_id, date_trunc('month', job_date)::DATE AS month_start,
           sum(hours_sold) AS hours_sold, sum(hours_clocked) AS hours_clocked,
           sum(labour_sales) AS labour_sales, sum(parts_sales - parts_cost) AS parts_gross
    FROM fact_workshop_job
    GROUP BY ALL
)
SELECT
    a.technician_id,
    t.tech_code,
    t.grade,
    t.site_id,
    s.site_name,
    a.month_start,
    a.hours_attended,
    coalesce(j.hours_clocked, 0)                                 AS hours_clocked,
    coalesce(j.hours_sold, 0)                                    AS hours_sold,
    coalesce(j.labour_sales, 0)                                  AS labour_sales,
    coalesce(j.parts_gross, 0)                                   AS parts_gross,
    round(j.hours_sold / nullif(j.hours_clocked, 0), 4)          AS efficiency,
    round(j.hours_clocked / a.hours_attended, 4)                 AS utilisation,
    round(j.hours_sold / a.hours_attended, 4)                    AS productivity
FROM fact_tech_attendance AS a
JOIN dim_technician AS t USING (technician_id)
JOIN dim_site AS s ON s.site_id = t.site_id
LEFT JOIN jobs AS j USING (technician_id, month_start);

-- Aftersales gross and overhead absorption by site and month.
-- Absorption = aftersales gross profit / site overheads: the share of fixed cost covered without selling a car.
CREATE OR REPLACE VIEW v_site_month_aftersales AS
SELECT
    m.site_id,
    m.site_name,
    m.month_start,
    sum(m.hours_sold)                                            AS hours_sold,
    sum(m.hours_clocked)                                         AS hours_clocked,
    sum(m.hours_attended)                                        AS hours_attended,
    sum(m.labour_sales)                                          AS labour_sales,
    sum(m.hours_attended) * 30                                   AS technician_cost,
    sum(m.parts_gross)                                           AS parts_gross,
    sum(m.labour_sales) - sum(m.hours_attended) * 30 + sum(m.parts_gross) AS aftersales_gross,
    any_value(s.monthly_overheads)                               AS overheads,
    round((sum(m.labour_sales) - sum(m.hours_attended) * 30 + sum(m.parts_gross))
          / any_value(s.monthly_overheads), 4)                   AS absorption
FROM v_tech_month AS m
JOIN dim_site AS s USING (site_id)
GROUP BY m.site_id, m.site_name, m.month_start;

-- Year scorecard per site plus a group total row, in one pass with GROUPING SETS.
CREATE OR REPLACE VIEW v_site_scorecard AS
WITH sales AS (
    SELECT site_name,
           count(*) FILTER (WHERE stock_type = 'new')                         AS new_units,
           count(*) FILTER (WHERE stock_type = 'used')                        AS used_units,
           sum(total_gross)                                                   AS vehicle_gross,
           avg(total_gross) FILTER (WHERE stock_type = 'used')                AS used_gpu,
           avg(finance_flag::INTEGER)                                         AS finance_penetration,
           avg(days_in_stock) FILTER (WHERE stock_type = 'used')              AS used_days_to_sell,
           grouping(site_name)                                                AS is_total
    FROM v_vehicle_sale
    GROUP BY GROUPING SETS ((site_name), ())
),
targets AS (
    SELECT site_name, sum(units) / sum(unit_target) AS target_attainment
    FROM v_site_month_sales
    GROUP BY GROUPING SETS ((site_name), ())
),
aftersales AS (
    SELECT site_name,
           sum(hours_sold) / sum(hours_clocked)                               AS efficiency,
           sum(hours_clocked) / sum(hours_attended)                           AS utilisation,
           sum(aftersales_gross)                                              AS aftersales_gross,
           sum(aftersales_gross) / sum(overheads)                             AS absorption
    FROM v_site_month_aftersales
    GROUP BY GROUPING SETS ((site_name), ())
),
aged AS (
    SELECT site_name, avg((age_band = '90+')::INTEGER) AS share_over_90
    FROM v_used_stock_weekly
    GROUP BY GROUPING SETS ((site_name), ())
)
SELECT
    coalesce(sales.site_name, 'Group')                           AS site_name,
    sales.is_total = 1                                           AS is_total,
    sales.new_units,
    sales.used_units,
    round(targets.target_attainment, 4)                          AS target_attainment,
    round(sales.vehicle_gross, 2)                                AS vehicle_gross,
    round(sales.used_gpu, 2)                                     AS used_gpu,
    round(sales.finance_penetration, 4)                          AS finance_penetration,
    round(sales.used_days_to_sell, 1)                            AS used_days_to_sell,
    round(aged.share_over_90, 4)                                 AS used_stock_over_90,
    round(aftersales.efficiency, 4)                              AS efficiency,
    round(aftersales.utilisation, 4)                             AS utilisation,
    round(aftersales.aftersales_gross, 2)                        AS aftersales_gross,
    round(aftersales.absorption, 4)                              AS absorption
FROM sales
JOIN targets ON targets.site_name IS NOT DISTINCT FROM sales.site_name
JOIN aftersales ON aftersales.site_name IS NOT DISTINCT FROM sales.site_name
JOIN aged ON aged.site_name IS NOT DISTINCT FROM sales.site_name
ORDER BY is_total, site_name;
