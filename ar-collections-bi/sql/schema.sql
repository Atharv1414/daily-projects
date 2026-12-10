-- Accounts receivable star schema for Holloway Trade Supplies (DuckDB).
-- Tables are created in dependency order: dimensions first, then facts.
-- Every date column in a fact is a role-playing foreign key to dim_date.

CREATE TABLE etl_batch (
    batch_id      INTEGER PRIMARY KEY,
    seed          INTEGER NOT NULL,
    report_start  DATE    NOT NULL,   -- first month shown in reports (earlier months only warm up balances)
    as_of_date    DATE    NOT NULL    -- ledger cut-off: the latest month end
);

CREATE TABLE dim_date (
    date_key      DATE PRIMARY KEY,
    year          INTEGER NOT NULL,
    quarter       INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month         INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name    VARCHAR NOT NULL,
    month_start   DATE    NOT NULL,
    is_month_end  BOOLEAN NOT NULL,
    fiscal_year   INTEGER NOT NULL,   -- fiscal year starts 1 April
    is_weekday    BOOLEAN NOT NULL
);

CREATE TABLE dim_ageing_bucket (
    bucket_key          INTEGER PRIMARY KEY,
    bucket_label        VARCHAR NOT NULL UNIQUE,
    min_days_past_due   INTEGER NOT NULL,
    max_days_past_due   INTEGER NOT NULL,
    CHECK (min_days_past_due <= max_days_past_due)
);

CREATE TABLE dim_collector (
    collector_key   INTEGER PRIMARY KEY,
    collector_name  VARCHAR NOT NULL,
    team_region     VARCHAR NOT NULL
);

CREATE TABLE dim_customer (
    customer_key        INTEGER PRIMARY KEY,
    account_code        VARCHAR NOT NULL UNIQUE,
    customer_name       VARCHAR NOT NULL,
    segment             VARCHAR NOT NULL,
    region              VARCHAR NOT NULL,
    payment_terms_days  INTEGER NOT NULL CHECK (payment_terms_days > 0),
    credit_limit        DECIMAL(14, 2) NOT NULL CHECK (credit_limit > 0),
    risk_band           VARCHAR NOT NULL CHECK (risk_band IN ('A', 'B', 'C', 'D')),
    collector_key       INTEGER NOT NULL REFERENCES dim_collector (collector_key)
);

-- One row per sales invoice (transaction grain). Write-offs are recorded on the invoice.
CREATE TABLE fact_invoice (
    invoice_key         INTEGER PRIMARY KEY,
    invoice_no          VARCHAR NOT NULL UNIQUE,
    customer_key        INTEGER NOT NULL REFERENCES dim_customer (customer_key),
    invoice_date        DATE    NOT NULL REFERENCES dim_date (date_key),
    amount              DECIMAL(14, 2) NOT NULL CHECK (amount > 0),
    due_date            DATE    NOT NULL REFERENCES dim_date (date_key),
    is_disputed         BOOLEAN NOT NULL,
    dispute_reason      VARCHAR,
    written_off_amount  DECIMAL(14, 2) NOT NULL DEFAULT 0 CHECK (written_off_amount >= 0),
    written_off_date    DATE REFERENCES dim_date (date_key),
    CHECK (due_date >= invoice_date),
    CHECK (is_disputed = (dispute_reason IS NOT NULL)),
    CHECK ((written_off_amount > 0) = (written_off_date IS NOT NULL))
);

-- One row per cash receipt allocated to an invoice (transaction grain).
CREATE TABLE fact_payment (
    payment_key     INTEGER PRIMARY KEY,
    invoice_key     INTEGER NOT NULL REFERENCES fact_invoice (invoice_key),
    customer_key    INTEGER NOT NULL REFERENCES dim_customer (customer_key),
    payment_date    DATE    NOT NULL REFERENCES dim_date (date_key),
    amount          DECIMAL(14, 2) NOT NULL CHECK (amount > 0),
    payment_method  VARCHAR NOT NULL
);
