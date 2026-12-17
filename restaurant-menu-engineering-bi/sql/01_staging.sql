-- 01_staging.sql
-- Load the raw till and costing exports with explicit types, remove re-exported duplicates
-- and quarantine lines that cannot be trusted. {raw_dir} is substituted by the loader.

CREATE OR REPLACE TABLE raw_sites AS
SELECT * FROM read_csv('{raw_dir}/sites.csv', header = true, columns = {
    'site_code': 'VARCHAR', 'site_name': 'VARCHAR', 'town': 'VARCHAR',
    'seats': 'INTEGER', 'opened_on': 'DATE'});

CREATE OR REPLACE TABLE raw_menu_price_list AS
SELECT * FROM read_csv('{raw_dir}/menu_price_list.csv', header = true, columns = {
    'item_code': 'VARCHAR', 'item_name': 'VARCHAR', 'category': 'VARCHAR',
    'price_inc_vat': 'DECIMAL(8,2)', 'recipe_cost': 'DECIMAL(8,2)', 'effective_from': 'DATE'});

CREATE OR REPLACE TABLE raw_checks AS
SELECT * FROM read_csv('{raw_dir}/checks.csv', header = true, columns = {
    'check_id': 'VARCHAR', 'site_code': 'VARCHAR', 'opened_at': 'TIMESTAMP',
    'channel': 'VARCHAR', 'covers': 'INTEGER'});

CREATE OR REPLACE TABLE raw_check_lines AS
SELECT * FROM read_csv('{raw_dir}/check_lines.csv', header = true, columns = {
    'line_id': 'VARCHAR', 'check_id': 'VARCHAR', 'item_code': 'VARCHAR', 'qty': 'INTEGER',
    'unit_price_inc_vat': 'DECIMAL(8,2)', 'is_comp': 'BOOLEAN', 'line_status': 'VARCHAR'});

CREATE OR REPLACE TABLE raw_labour_daily AS
SELECT * FROM read_csv('{raw_dir}/labour_daily.csv', header = true, columns = {
    'site_code': 'VARCHAR', 'business_date': 'DATE',
    'labour_hours': 'DECIMAL(8,1)', 'labour_cost': 'DECIMAL(10,2)'});

-- A re-export repeats a line exactly; keep one copy of each line_id.
CREATE OR REPLACE TABLE stg_check_lines AS
SELECT *
FROM raw_check_lines
QUALIFY row_number() OVER (PARTITION BY line_id ORDER BY line_id) = 1;

-- Lines that are not voided but cannot be costed or attached to a bill.
CREATE OR REPLACE TABLE quarantine_check_lines AS
SELECT l.*,
       CASE
           WHEN c.check_id IS NULL THEN 'check_id not found in checks export'
           WHEN NOT EXISTS (SELECT 1 FROM raw_menu_price_list p WHERE p.item_code = l.item_code)
               THEN 'item_code not on menu price list'
           WHEN l.qty <= 0 THEN 'non-positive quantity'
       END AS reason
FROM stg_check_lines AS l
LEFT JOIN raw_checks AS c USING (check_id)
WHERE l.line_status = 'OK'
  AND (c.check_id IS NULL
       OR l.qty <= 0
       OR NOT EXISTS (SELECT 1 FROM raw_menu_price_list p WHERE p.item_code = l.item_code));

-- Clean, sellable lines: not voided and not quarantined.
CREATE OR REPLACE TABLE stg_valid_lines AS
SELECT l.*
FROM stg_check_lines AS l
WHERE l.line_status = 'OK'
  AND NOT EXISTS (SELECT 1 FROM quarantine_check_lines q WHERE q.line_id = l.line_id);
