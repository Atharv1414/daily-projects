-- The orchestrator's own state: one row per saga plus an append-only timeline.
CREATE TABLE products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    price_pence INTEGER NOT NULL CHECK (price_pence > 0)
);

CREATE TABLE sagas (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    request_hash TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    order_json TEXT NOT NULL,
    total_pence INTEGER NOT NULL CHECK (total_pence > 0),
    status TEXT NOT NULL CHECK (status IN ('Running', 'Compensating', 'Completed', 'Compensated', 'Stuck')),
    step_index INTEGER NOT NULL CHECK (step_index >= 0),
    attempt INTEGER NOT NULL DEFAULT 0 CHECK (attempt >= 0),
    next_attempt_at INTEGER NOT NULL,          -- unix ms, so the due-work index sorts numerically
    cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK (cancel_requested IN (0, 1)),
    failure_reason TEXT,
    data_json TEXT NOT NULL DEFAULT '{}',
    version INTEGER NOT NULL DEFAULT 0,
    lease_owner TEXT,
    lease_until INTEGER,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    finished_at INTEGER
);

-- The claim query only looks at active sagas, so a partial index keeps it small as finished sagas pile up.
CREATE INDEX ix_sagas_due ON sagas (next_attempt_at) WHERE status IN ('Running', 'Compensating');
CREATE INDEX ix_sagas_customer ON sagas (customer_id, created_at);
CREATE INDEX ix_sagas_stuck ON sagas (updated_at) WHERE status = 'Stuck';

CREATE TABLE saga_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    saga_id TEXT NOT NULL REFERENCES sagas (id),
    at INTEGER NOT NULL,
    action TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    outcome TEXT,
    decision TEXT NOT NULL,
    detail TEXT,
    worker TEXT,
    duration_ms REAL
);

CREATE INDEX ix_saga_events_saga ON saga_events (saga_id, seq);
