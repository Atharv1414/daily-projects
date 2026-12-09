-- Item master, product structure, routings and the demand and supply the planner works from.
CREATE TABLE items (
    code          TEXT PRIMARY KEY,
    description   TEXT NOT NULL,
    sourcing      TEXT NOT NULL CHECK (sourcing IN ('Make', 'Buy')),
    lead_days     INTEGER NOT NULL CHECK (lead_days BETWEEN 0 AND 365),
    on_hand       TEXT NOT NULL,
    allocated     TEXT NOT NULL,
    safety_stock  TEXT NOT NULL,
    unit_cost     TEXT NOT NULL,
    lot_policy    TEXT NOT NULL
);

CREATE TABLE bom_lines (
    parent          TEXT NOT NULL REFERENCES items (code),
    component       TEXT NOT NULL REFERENCES items (code),
    quantity_per    TEXT NOT NULL,
    scrap_rate      TEXT NOT NULL DEFAULT '0',
    effective_from  TEXT,
    effective_to    TEXT,
    CHECK (parent <> component),
    UNIQUE (parent, component, effective_from)
);

CREATE INDEX ix_bom_component ON bom_lines (component);

CREATE TABLE work_centres (
    code           TEXT PRIMARY KEY,
    description    TEXT NOT NULL,
    hours_per_day  TEXT NOT NULL,
    efficiency     TEXT NOT NULL
);

CREATE TABLE operations (
    item          TEXT NOT NULL REFERENCES items (code),
    sequence      INTEGER NOT NULL,
    work_centre   TEXT NOT NULL REFERENCES work_centres (code),
    setup_hours   TEXT NOT NULL,
    run_hours     TEXT NOT NULL,
    PRIMARY KEY (item, sequence)
);

CREATE TABLE demands (
    id        TEXT PRIMARY KEY,
    item      TEXT NOT NULL REFERENCES items (code),
    due       TEXT NOT NULL,
    quantity  TEXT NOT NULL,
    kind      TEXT NOT NULL CHECK (kind IN ('SalesOrder', 'Forecast'))
);

CREATE INDEX ix_demands_item ON demands (item);

CREATE TABLE receipts (
    id        TEXT PRIMARY KEY,
    item      TEXT NOT NULL REFERENCES items (code),
    due       TEXT NOT NULL,
    quantity  TEXT NOT NULL
);

CREATE INDEX ix_receipts_item ON receipts (item);
