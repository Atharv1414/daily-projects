-- Projection checkpoints live in the same database as the read models, so a projection's rows and
-- its checkpoint commit in one transaction: each event is applied exactly once, even after a crash.
CREATE TABLE projection_checkpoints (
    name        TEXT PRIMARY KEY,
    position    INTEGER NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE TABLE policy_summary (
    stream_id         TEXT PRIMARY KEY,
    quote_reference   TEXT NOT NULL,
    policy_number     TEXT UNIQUE,
    holder_name       TEXT NOT NULL,
    postcode          TEXT NOT NULL,
    postcode_area     TEXT NOT NULL,
    status            TEXT NOT NULL,
    term              INTEGER NOT NULL DEFAULT 0,
    inception         TEXT,
    expiry            TEXT,
    annual_gross_pence INTEGER NOT NULL,
    open_claims       INTEGER NOT NULL DEFAULT 0,
    paid_claims_pence INTEGER NOT NULL DEFAULT 0,
    version           INTEGER NOT NULL,
    last_position     INTEGER NOT NULL
);

CREATE INDEX ix_policy_summary_status ON policy_summary (status, postcode_area);

-- Every money movement, one row per event: the finance view of the book.
CREATE TABLE premium_transactions (
    global_position  INTEGER PRIMARY KEY,
    stream_id        TEXT NOT NULL,
    policy_number    TEXT NOT NULL,
    kind             TEXT NOT NULL,
    accounting_month TEXT NOT NULL,
    gross_pence      INTEGER NOT NULL,
    ipt_pence        INTEGER NOT NULL
);

CREATE INDEX ix_premium_transactions_month ON premium_transactions (accounting_month, kind);
