-- Reporting views over the ticket sales star schema.

CREATE OR REPLACE VIEW vw_daily_route_revenue AS
SELECT
    d.full_date,
    r.depot,
    r.route_id,
    COUNT(*)                         AS tickets,
    SUM(f.fare_pence) / 100.0        AS revenue_gbp,
    ROUND(AVG(f.fare_pence) / 100.0, 2) AS avg_fare_gbp
FROM fact_ticket_sale AS f
JOIN dim_date  AS d ON d.date_key = f.date_key
JOIN dim_route AS r ON r.route_key = f.route_key
GROUP BY ALL;

CREATE OR REPLACE VIEW vw_payment_mix AS
SELECT
    payment_method,
    COUNT(*) AS tickets,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_pct
FROM fact_ticket_sale
GROUP BY payment_method;

CREATE OR REPLACE VIEW vw_route_revenue_rank AS
SELECT
    depot,
    route_id,
    SUM(revenue_gbp) AS revenue_gbp,
    RANK() OVER (PARTITION BY depot ORDER BY SUM(revenue_gbp) DESC) AS rank_in_depot
FROM vw_daily_route_revenue
GROUP BY depot, route_id;

CREATE OR REPLACE VIEW vw_file_health AS
SELECT
    depot,
    COUNT(*) FILTER (WHERE status = 'loaded')      AS files_loaded,
    COUNT(*) FILTER (WHERE status = 'quarantined') AS files_quarantined,
    COUNT(*) FILTER (WHERE status = 'duplicate')   AS files_duplicate,
    COALESCE(SUM(rows_rejected) FILTER (WHERE status = 'loaded'), 0)  AS rows_rejected,
    COALESCE(SUM(rows_in) FILTER (WHERE status = 'quarantined'), 0)   AS rows_quarantined
FROM etl_file_manifest
GROUP BY depot;
