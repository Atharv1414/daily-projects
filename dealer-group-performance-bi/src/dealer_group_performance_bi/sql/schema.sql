-- Star schema for the dealer group. Dimensions first, then facts.

-- Drop this project's own tables first (facts before dimensions) so a kept --db file can be rebuilt.
DROP TABLE IF EXISTS fact_vehicle_stock;
DROP TABLE IF EXISTS fact_workshop_job;
DROP TABLE IF EXISTS fact_tech_attendance;
DROP TABLE IF EXISTS fact_unit_target;
DROP TABLE IF EXISTS dim_technician;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_site;

CREATE TABLE dim_site (
    site_id            INTEGER PRIMARY KEY,
    site_name          VARCHAR NOT NULL,
    area               VARCHAR NOT NULL,
    monthly_overheads  DECIMAL(12, 2) NOT NULL
);

-- Calendar built in SQL: one row per day from the first stock intake to year end.
CREATE TABLE dim_date AS
SELECT
    d::DATE                          AS date_key,
    year(d)                          AS year,
    month(d)                         AS month,
    date_trunc('month', d)::DATE     AS month_start,
    strftime(d, '%b')                AS month_name,
    isodow(d)                        AS iso_dow,
    month(d) IN (3, 9)               AS is_plate_month
FROM range(DATE '2025-10-01', DATE '2027-01-01', INTERVAL 1 DAY) AS t(d);

CREATE TABLE dim_technician (
    technician_id  INTEGER PRIMARY KEY,
    site_id        INTEGER NOT NULL REFERENCES dim_site (site_id),
    tech_code      VARCHAR NOT NULL UNIQUE,
    grade          VARCHAR NOT NULL CHECK (grade IN ('Master', 'Technician', 'Apprentice'))
);

-- Accumulating snapshot: one row per vehicle, filled in as it moves from stock-in to sale.
CREATE TABLE fact_vehicle_stock (
    vehicle_id          INTEGER PRIMARY KEY,
    registration_ref    VARCHAR NOT NULL UNIQUE,
    site_id             INTEGER NOT NULL REFERENCES dim_site (site_id),
    stock_type          VARCHAR NOT NULL CHECK (stock_type IN ('new', 'used')),
    make                VARCHAR NOT NULL,
    segment             VARCHAR NOT NULL,
    stock_in_date       DATE NOT NULL,
    sold_date           DATE,
    list_price          DECIMAL(12, 2) NOT NULL,
    purchase_cost       DECIMAL(12, 2) NOT NULL,
    prep_cost           DECIMAL(12, 2) NOT NULL,
    sale_price          DECIMAL(12, 2),
    finance_flag        BOOLEAN,
    finance_commission  DECIMAL(12, 2),
    addon_gross         DECIMAL(12, 2),
    CHECK (sold_date IS NULL OR sold_date >= stock_in_date)
);

-- Transaction fact: one row per workshop job.
CREATE TABLE fact_workshop_job (
    job_id         INTEGER PRIMARY KEY,
    site_id        INTEGER NOT NULL REFERENCES dim_site (site_id),
    technician_id  INTEGER NOT NULL REFERENCES dim_technician (technician_id),
    job_date       DATE NOT NULL,
    job_type       VARCHAR NOT NULL,
    hours_sold     DECIMAL(8, 2) NOT NULL CHECK (hours_sold > 0),
    hours_clocked  DECIMAL(8, 2) NOT NULL CHECK (hours_clocked > 0),
    labour_sales   DECIMAL(12, 2) NOT NULL,
    parts_sales    DECIMAL(12, 2) NOT NULL,
    parts_cost     DECIMAL(12, 2) NOT NULL
);

-- Periodic snapshot: hours each technician was at work, by month.
CREATE TABLE fact_tech_attendance (
    technician_id   INTEGER NOT NULL REFERENCES dim_technician (technician_id),
    month_start     DATE NOT NULL,
    hours_attended  DECIMAL(8, 2) NOT NULL,
    PRIMARY KEY (technician_id, month_start)
);

CREATE TABLE fact_unit_target (
    site_id      INTEGER NOT NULL REFERENCES dim_site (site_id),
    month_start  DATE NOT NULL,
    stock_type   VARCHAR NOT NULL,
    unit_target  INTEGER NOT NULL,
    PRIMARY KEY (site_id, month_start, stock_type)
);
