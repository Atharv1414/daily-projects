-- Stand-ins for the downstream services. In production each would own its own database; here they share the file
-- but never each other's tables, and every write goes through an idempotency record in the same transaction.
CREATE TABLE participant_requests (
    idempotency_key TEXT PRIMARY KEY,
    participant TEXT NOT NULL,
    outcome TEXT NOT NULL,
    reason TEXT,
    data_json TEXT NOT NULL DEFAULT '{}',
    at INTEGER NOT NULL
);

CREATE TABLE stock (
    sku TEXT PRIMARY KEY REFERENCES products (sku),
    opening INTEGER NOT NULL CHECK (opening >= 0),
    on_hand INTEGER NOT NULL CHECK (on_hand >= 0),
    reserved INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    CHECK (reserved <= on_hand)
);

CREATE TABLE reservations (
    id TEXT PRIMARY KEY,
    saga_id TEXT NOT NULL,
    sku TEXT NOT NULL REFERENCES stock (sku),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    status TEXT NOT NULL CHECK (status IN ('Held', 'Released', 'Committed'))
);

CREATE INDEX ix_reservations_saga ON reservations (saga_id);

CREATE TABLE payments (
    id TEXT PRIMARY KEY,
    saga_id TEXT NOT NULL UNIQUE,
    amount_pence INTEGER NOT NULL CHECK (amount_pence > 0),
    status TEXT NOT NULL CHECK (status IN ('Authorised', 'Voided', 'Captured')),
    captured_at INTEGER
);

CREATE TABLE shipments (
    id TEXT PRIMARY KEY,
    saga_id TEXT NOT NULL UNIQUE,
    postcode TEXT NOT NULL,
    service TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Booked', 'Cancelled'))
);

CREATE TABLE emails (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    saga_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    template TEXT NOT NULL,
    at INTEGER NOT NULL
);
