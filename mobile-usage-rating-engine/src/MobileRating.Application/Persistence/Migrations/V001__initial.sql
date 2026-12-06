-- Core rating schema. Money is stored as TEXT (invariant decimal) so pence are never lost to floating point.
CREATE TABLE subscribers (
    msisdn TEXT PRIMARY KEY,
    plan_code TEXT NOT NULL,
    joined_on TEXT NOT NULL,
    spend_cap TEXT NULL,
    premium_opt_in INTEGER NOT NULL DEFAULT 0 CHECK (premium_opt_in IN (0, 1)),
    created_at TEXT NOT NULL
);

-- Raw records exactly as received. (source, event_id) is the idempotency key from the mediation platform.
CREATE TABLE usage_events (
    source TEXT NOT NULL,
    event_id TEXT NOT NULL,
    msisdn TEXT NOT NULL REFERENCES subscribers (msisdn),
    usage_type TEXT NOT NULL CHECK (usage_type IN ('Voice', 'Sms', 'Data')),
    started_at TEXT NOT NULL,
    started_ticks INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    called_number TEXT NULL,
    country TEXT NOT NULL,
    cycle TEXT NOT NULL,
    received_at TEXT NOT NULL,
    PRIMARY KEY (source, event_id)
) WITHOUT ROWID;

CREATE INDEX ix_usage_subscriber_cycle ON usage_events (msisdn, cycle, started_ticks, event_id);

-- Rated output. rated_cycle is the allowance period; bill_cycle is the bill it lands on (later for late records).
CREATE TABLE rated_events (
    source TEXT NOT NULL,
    event_id TEXT NOT NULL,
    msisdn TEXT NOT NULL,
    rated_cycle TEXT NOT NULL,
    bill_cycle TEXT NOT NULL,
    started_at TEXT NOT NULL,
    started_ticks INTEGER NOT NULL,
    usage_type TEXT NOT NULL,
    category TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    from_allowance INTEGER NOT NULL,
    chargeable INTEGER NOT NULL,
    charge TEXT NOT NULL,
    pass_fee TEXT NOT NULL,
    outcome TEXT NOT NULL,
    note TEXT NULL,
    PRIMARY KEY (source, event_id),
    FOREIGN KEY (source, event_id) REFERENCES usage_events (source, event_id)
) WITHOUT ROWID;

CREATE INDEX ix_rated_bill ON rated_events (msisdn, bill_cycle);
CREATE INDEX ix_rated_cycle ON rated_events (msisdn, rated_cycle, started_ticks, event_id);

CREATE TABLE cycle_state (
    msisdn TEXT NOT NULL,
    cycle TEXT NOT NULL,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (msisdn, cycle)
) WITHOUT ROWID;

CREATE TABLE cycle_closures (
    cycle TEXT PRIMARY KEY,
    closed_at TEXT NOT NULL,
    bills INTEGER NOT NULL,
    total TEXT NOT NULL
);

CREATE TABLE bills (
    msisdn TEXT NOT NULL,
    cycle TEXT NOT NULL,
    total TEXT NOT NULL,
    bill_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (msisdn, cycle)
) WITHOUT ROWID;
