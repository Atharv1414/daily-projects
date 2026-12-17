-- 05_quality.sql
-- Data-quality checks run after every build. Each row is one check with the number of
-- offending rows; the build fails loudly if any check with severity 'error' is non-zero.

CREATE OR REPLACE TABLE dq_results AS
SELECT * FROM (VALUES
    ('error', 'every valid line lands in fact_sales_line',
        (SELECT count(*) FROM stg_valid_lines) - (SELECT count(*) FROM fact_sales_line)),
    ('error', 'line_id is unique in fact_sales_line',
        (SELECT count(*) - count(DISTINCT line_id) FROM fact_sales_line)),
    ('error', 'menu item versions do not overlap',
        (SELECT count(*) FROM dim_menu_item a JOIN dim_menu_item b
            ON a.item_code = b.item_code AND a.item_sk < b.item_sk
           AND a.valid_from <= b.valid_to AND b.valid_from <= a.valid_to)),
    ('error', 'exactly one current version per menu item',
        (SELECT count(*) FROM (SELECT item_code FROM dim_menu_item
            GROUP BY item_code HAVING count(*) FILTER (WHERE is_current) <> 1))),
    ('error', 'every site has labour on every trading day',
        (SELECT count(*) FROM (SELECT DISTINCT site_key, date_key FROM fact_check) c
            ANTI JOIN fact_labour_day l USING (site_key, date_key))),
    ('warn', 'till price differs from price list',
        (SELECT count(*) FROM fact_sales_line WHERE price_mismatch)),
    ('warn', 'lines quarantined',
        (SELECT count(*) FROM quarantine_check_lines)),
    ('info', 'duplicate lines removed',
        (SELECT count(*) FROM raw_check_lines) - (SELECT count(*) FROM stg_check_lines)),
    ('info', 'voided lines excluded',
        (SELECT count(*) FROM stg_check_lines WHERE line_status = 'VOID'))
) AS t(severity, check_name, failing_rows);
