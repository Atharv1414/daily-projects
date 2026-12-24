-- Star schema for the Bronquara (fictional) commercial performance mart.
-- Grain of every fact table: one hospital account x one calendar month,
-- except fact_region_target (one region x one month) and fact_market_units (+ product).

CREATE TABLE dim_month (
    month_key   INTEGER PRIMARY KEY,   -- yyyymm
    month_start DATE NOT NULL,
    year        INTEGER NOT NULL,
    month       INTEGER NOT NULL,
    quarter     INTEGER NOT NULL,
    month_label VARCHAR NOT NULL
);

CREATE TABLE dim_region (
    region_key  INTEGER PRIMARY KEY,
    region_name VARCHAR NOT NULL UNIQUE,
    nation      VARCHAR NOT NULL
);

CREATE TABLE dim_account (
    account_key  INTEGER PRIMARY KEY,
    account_code VARCHAR NOT NULL UNIQUE,
    account_name VARCHAR NOT NULL,
    region_key   INTEGER NOT NULL REFERENCES dim_region (region_key),
    segment      VARCHAR NOT NULL
        CHECK (segment IN ('Specialist centre', 'Teaching hospital', 'District general'))
);

CREATE TABLE dim_product (
    product_key  INTEGER PRIMARY KEY,
    product_name VARCHAR NOT NULL,
    is_own_brand BOOLEAN NOT NULL
);

-- Ex-factory sales of our brand to each hospital pharmacy.
CREATE TABLE fact_sales (
    month_key   INTEGER NOT NULL REFERENCES dim_month (month_key),
    account_key INTEGER NOT NULL REFERENCES dim_account (account_key),
    units       INTEGER NOT NULL CHECK (units >= 0),
    gross_sales DECIMAL(14, 2) NOT NULL,
    net_sales   DECIMAL(14, 2) NOT NULL,
    PRIMARY KEY (month_key, account_key)
);

-- Hospital market data: units for every brand in the treatment class.
CREATE TABLE fact_market_units (
    month_key   INTEGER NOT NULL REFERENCES dim_month (month_key),
    account_key INTEGER NOT NULL REFERENCES dim_account (account_key),
    product_key INTEGER NOT NULL REFERENCES dim_product (product_key),
    units       INTEGER NOT NULL CHECK (units >= 0),
    PRIMARY KEY (month_key, account_key, product_key)
);

-- Patient flow on our brand plus the eligible patient pool at each account.
CREATE TABLE fact_patients (
    month_key         INTEGER NOT NULL REFERENCES dim_month (month_key),
    account_key       INTEGER NOT NULL REFERENCES dim_account (account_key),
    new_starts        INTEGER NOT NULL CHECK (new_starts >= 0),
    stops             INTEGER NOT NULL CHECK (stops >= 0),
    active_patients   INTEGER NOT NULL CHECK (active_patients >= 0),
    eligible_patients INTEGER NOT NULL CHECK (eligible_patients > 0),
    PRIMARY KEY (month_key, account_key)
);

-- Face-to-face and remote calls by the field team (CRM extract).
CREATE TABLE fact_field_calls (
    month_key   INTEGER NOT NULL REFERENCES dim_month (month_key),
    account_key INTEGER NOT NULL REFERENCES dim_account (account_key),
    calls       INTEGER NOT NULL CHECK (calls >= 0),
    PRIMARY KEY (month_key, account_key)
);

-- Budget-year targets, set at region level.
CREATE TABLE fact_region_target (
    month_key        INTEGER NOT NULL REFERENCES dim_month (month_key),
    region_key       INTEGER NOT NULL REFERENCES dim_region (region_key),
    target_units     INTEGER NOT NULL,
    target_net_sales DECIMAL(14, 2) NOT NULL,
    PRIMARY KEY (month_key, region_key)
);
