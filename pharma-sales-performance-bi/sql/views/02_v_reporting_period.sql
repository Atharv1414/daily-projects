-- The reporting window: year-to-date to the latest loaded month, and the same months last year.
CREATE OR REPLACE VIEW v_reporting_period AS
SELECT
    MAX(month_key) AS latest_month_key,
    MAX(month_key) // 100 AS cy,
    MAX(month_key) % 100 AS last_month,
    MAX(month_key) // 100 - 1 AS py
FROM dim_month;
