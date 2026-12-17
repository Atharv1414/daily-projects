-- 02_dimensions.sql
-- Conformed dimensions. dim_menu_item is a Slowly Changing Dimension (Type 2): every price
-- or recipe-cost change opens a new version, so each sale is costed at the price and cost
-- that applied on the day it was sold.

CREATE OR REPLACE TABLE dim_date AS
WITH bounds AS (
    SELECT min(opened_at)::DATE AS d0, max(opened_at)::DATE AS d1 FROM raw_checks
)
SELECT CAST(strftime(d, '%Y%m%d') AS INTEGER)      AS date_key,
       d::DATE                                       AS calendar_date,
       dayname(d)                                    AS weekday_name,
       isodow(d)                                     AS weekday_num,
       isodow(d) >= 6                                AS is_weekend,
       date_trunc('week', d)::DATE                   AS week_start,
       date_trunc('month', d)::DATE                  AS month_start,
       strftime(d, '%Y-%m')                          AS year_month,
       year(d) || '-Q' || quarter(d)                 AS year_quarter,
       -- UK hospitality groups often run an October financial year.
       'FY' || right(CAST(year(d + INTERVAL 3 MONTH) AS VARCHAR), 2) AS fiscal_year
FROM bounds, range(d0, d1 + INTERVAL 1 DAY, INTERVAL 1 DAY) AS t(d);

CREATE OR REPLACE TABLE dim_site AS
SELECT row_number() OVER (ORDER BY site_code) AS site_key,
       site_code, site_name, town, seats, opened_on
FROM raw_sites;

CREATE OR REPLACE TABLE dim_menu_item AS
SELECT row_number() OVER (ORDER BY item_code, effective_from)                 AS item_sk,
       item_code,
       item_name,
       category,
       price_inc_vat,
       round(price_inc_vat / 1.2, 4)                                         AS price_ex_vat,
       recipe_cost,
       round(recipe_cost / (price_inc_vat / 1.2), 4)                         AS food_cost_pct,
       effective_from                                                        AS valid_from,
       coalesce(lead(effective_from) OVER w - INTERVAL 1 DAY, DATE '9999-12-31')::DATE AS valid_to,
       lead(effective_from) OVER w IS NULL                                   AS is_current,
       row_number() OVER w                                                   AS version
FROM raw_menu_price_list
WINDOW w AS (PARTITION BY item_code ORDER BY effective_from);

CREATE OR REPLACE TABLE dim_channel (
    channel_code    VARCHAR PRIMARY KEY,
    channel_name    VARCHAR NOT NULL,
    commission_rate DECIMAL(5,4) NOT NULL   -- aggregator commission on net sales
);
INSERT INTO dim_channel VALUES
    ('DINE_IN',  'Dine-in',               0.0000),
    ('TAKEAWAY', 'Click & collect',       0.0000),
    ('DELIVERY', 'Delivery (aggregator)', 0.3000);

CREATE OR REPLACE TABLE dim_daypart (
    daypart    VARCHAR PRIMARY KEY,
    start_hour INTEGER NOT NULL,   -- inclusive
    end_hour   INTEGER NOT NULL    -- exclusive
);
INSERT INTO dim_daypart VALUES ('Lunch', 0, 16), ('Dinner', 16, 24);
