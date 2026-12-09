-- Results of each run. Planned orders and messages are kept per run so plans can be compared.
CREATE TABLE mrp_runs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at       TEXT NOT NULL,
    mode             TEXT NOT NULL CHECK (mode IN ('Regenerative', 'NetChange')),
    horizon_start    TEXT NOT NULL,
    weeks            INTEGER NOT NULL,
    input_version    INTEGER NOT NULL,
    -- Moves on when a planner firms an order from this run: firming is consistent with the plan, so it does not make it stale.
    firm_version     INTEGER NOT NULL,
    items_replanned  INTEGER NOT NULL,
    planned_orders   INTEGER NOT NULL,
    planned_value    TEXT NOT NULL,
    messages         INTEGER NOT NULL,
    elapsed_ms       REAL NOT NULL
);

CREATE TABLE planned_orders (
    run_id        INTEGER NOT NULL REFERENCES mrp_runs (id) ON DELETE CASCADE,
    id            TEXT NOT NULL,
    item          TEXT NOT NULL,
    sourcing      TEXT NOT NULL,
    quantity      TEXT NOT NULL,
    receipt_date  TEXT NOT NULL,
    release_date  TEXT NOT NULL,
    past_due      INTEGER NOT NULL,
    value         TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'Planned' CHECK (status IN ('Planned', 'Firmed')),
    firmed_as     TEXT,
    PRIMARY KEY (run_id, id)
);

CREATE INDEX ix_planned_orders_item ON planned_orders (run_id, item);

CREATE TABLE action_messages (
    run_id          INTEGER NOT NULL REFERENCES mrp_runs (id) ON DELETE CASCADE,
    seq             INTEGER NOT NULL,
    kind            TEXT NOT NULL,
    item            TEXT NOT NULL,
    reference       TEXT NOT NULL,
    quantity        TEXT NOT NULL,
    due_date        TEXT,
    suggested_date  TEXT,
    text            TEXT NOT NULL,
    PRIMARY KEY (run_id, seq)
);

CREATE INDEX ix_action_messages_kind ON action_messages (run_id, kind);
