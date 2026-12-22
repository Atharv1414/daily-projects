-- Bus ticket sales warehouse: star schema plus ETL control tables (DuckDB).

CREATE SEQUENCE IF NOT EXISTS seq_stop_key START 1;
CREATE SEQUENCE IF NOT EXISTS seq_route_key START 1;

CREATE TABLE IF NOT EXISTS dim_date (
    date_key    INTEGER PRIMARY KEY,          -- yyyymmdd
    full_date   DATE NOT NULL,
    day_name    VARCHAR NOT NULL,
    is_weekend  BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_route (
    route_key   INTEGER PRIMARY KEY DEFAULT nextval('seq_route_key'),
    route_id    VARCHAR NOT NULL UNIQUE,
    route_name  VARCHAR NOT NULL,
    depot       VARCHAR NOT NULL
);

-- Late-arriving dimension: a stop seen on a ticket before the reference feed
-- describes it is inserted as an inferred member and completed later in place.
CREATE TABLE IF NOT EXISTS dim_stop (
    stop_key     INTEGER PRIMARY KEY DEFAULT nextval('seq_stop_key'),
    stop_code    VARCHAR NOT NULL UNIQUE,
    stop_name    VARCHAR NOT NULL,
    locality     VARCHAR NOT NULL,
    is_inferred  BOOLEAN NOT NULL,
    inferred_at  TIMESTAMP,
    completed_at TIMESTAMP
);

-- Foreign keys are enforced by the loader (inner joins to every dimension) and checked
-- by tests, not declared: DuckDB cannot UPDATE a referenced row, which completing an
-- inferred stop member needs.
CREATE TABLE IF NOT EXISTS fact_ticket_sale (
    ticket_id        VARCHAR PRIMARY KEY,     -- degenerate dimension, idempotency key
    date_key         INTEGER NOT NULL,
    sold_at          TIMESTAMP NOT NULL,
    route_key        INTEGER NOT NULL,
    board_stop_key   INTEGER NOT NULL,
    alight_stop_key  INTEGER NOT NULL,
    ticket_type      VARCHAR NOT NULL,
    payment_method   VARCHAR NOT NULL,
    fare_pence       INTEGER NOT NULL CHECK (fare_pence >= 0),
    source_file      VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_file_manifest (
    file_name      VARCHAR PRIMARY KEY,
    sha256         VARCHAR NOT NULL,
    control_sha256 VARCHAR,                   -- NULL when the control file is missing
    depot          VARCHAR NOT NULL,
    file_date      DATE NOT NULL,
    status         VARCHAR NOT NULL,          -- loaded | quarantined | duplicate
    rows_in        INTEGER NOT NULL,
    rows_loaded    INTEGER NOT NULL,
    rows_rejected  INTEGER NOT NULL,
    reason         VARCHAR,
    processed_at   TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_manifest_sha ON etl_file_manifest (sha256);

CREATE TABLE IF NOT EXISTS etl_rejected_row (
    file_name   VARCHAR NOT NULL,
    row_number  INTEGER NOT NULL,
    ticket_id   VARCHAR,
    reason      VARCHAR NOT NULL,
    raw_record  VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_schema_change (
    depot        VARCHAR NOT NULL,
    file_name    VARCHAR NOT NULL,
    change_type  VARCHAR NOT NULL,            -- added | removed | type_changed
    column_name  VARCHAR NOT NULL,
    detail       VARCHAR,
    is_breaking  BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_watermark (
    depot           VARCHAR PRIMARY KEY,
    last_file_date  DATE NOT NULL
);
