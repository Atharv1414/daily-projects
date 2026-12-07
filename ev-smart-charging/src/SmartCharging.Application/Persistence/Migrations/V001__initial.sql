-- Site load-management tree. Times are ISO-8601 UTC text, which sorts correctly as text.
CREATE TABLE sites (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    import_capacity_kw REAL NOT NULL CHECK (import_capacity_kw > 0)
);

CREATE TABLE feeders (
    id TEXT NOT NULL,
    site_id TEXT NOT NULL REFERENCES sites (id),
    capacity_kw REAL NOT NULL CHECK (capacity_kw > 0),
    PRIMARY KEY (site_id, id)
) WITHOUT ROWID;

CREATE TABLE chargers (
    id TEXT PRIMARY KEY,
    site_id TEXT NOT NULL,
    feeder_id TEXT NOT NULL,
    rated_kw REAL NOT NULL CHECK (rated_kw > 0),
    direct_current INTEGER NOT NULL CHECK (direct_current IN (0, 1)),
    FOREIGN KEY (site_id, feeder_id) REFERENCES feeders (site_id, id)
);

-- One row per plug-in. max_kw is already min(vehicle, charger).
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    charger_id TEXT NOT NULL REFERENCES chargers (id),
    vehicle_ref TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('Visitor', 'Staff', 'Fleet')),
    plugged_in_at TEXT NOT NULL,
    departs_at TEXT NOT NULL,
    requested_wh INTEGER NOT NULL CHECK (requested_wh > 0),
    floor_wh INTEGER NOT NULL CHECK (floor_wh >= 0),
    max_kw REAL NOT NULL CHECK (max_kw > 0),
    delivered_wh INTEGER NOT NULL DEFAULT 0 CHECK (delivered_wh >= 0),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed')),
    stopped_at TEXT NULL,
    CHECK (departs_at > plugged_in_at),
    CHECK (floor_wh <= requested_wh)
);

-- The database itself refuses a second active session on the same charger, even under a race.
CREATE UNIQUE INDEX ux_sessions_one_active_per_charger ON sessions (charger_id) WHERE status = 'active';
CREATE INDEX ix_sessions_status ON sessions (status, charger_id);

-- Cumulative meter values from chargers. message_id is the charger's idempotency key.
CREATE TABLE meter_readings (
    message_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions (id),
    read_at TEXT NOT NULL,
    energy_wh INTEGER NOT NULL CHECK (energy_wh >= 0),
    received_at TEXT NOT NULL
) WITHOUT ROWID;

CREATE INDEX ix_meter_session_time ON meter_readings (session_id, read_at);

CREATE TABLE flex_events (
    id TEXT PRIMARY KEY,
    site_id TEXT NOT NULL REFERENCES sites (id),
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    import_cap_kw REAL NOT NULL CHECK (import_cap_kw >= 0),
    pounds_per_mwh TEXT NOT NULL,
    CHECK (ends_at > starts_at)
);

-- Every plan is kept (versioned per site) so a charger's limit can always be explained afterwards.
CREATE TABLE plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL REFERENCES sites (id),
    version INTEGER NOT NULL,
    strategy TEXT NOT NULL,
    created_at TEXT NOT NULL,
    horizon_start TEXT NOT NULL,
    slots INTEGER NOT NULL,
    elapsed_ms REAL NOT NULL,
    report_json TEXT NOT NULL,
    UNIQUE (site_id, version)
);

CREATE TABLE plan_setpoints (
    plan_id INTEGER NOT NULL REFERENCES plans (id),
    session_id TEXT NOT NULL,
    slot INTEGER NOT NULL,
    kw REAL NOT NULL CHECK (kw > 0),
    PRIMARY KEY (plan_id, session_id, slot)
) WITHOUT ROWID;
