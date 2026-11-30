CREATE TABLE claims_register (
    claim_id      TEXT PRIMARY KEY,
    stream_id     TEXT NOT NULL,
    policy_number TEXT NOT NULL,
    peril         TEXT NOT NULL,
    loss_date     TEXT NOT NULL,
    status        TEXT NOT NULL,
    reserve_pence INTEGER NOT NULL,
    paid_pence    INTEGER NOT NULL DEFAULT 0,
    notified_at   TEXT NOT NULL,
    closed_at     TEXT
);

CREATE INDEX ix_claims_register_peril ON claims_register (peril, status);

-- Private to the premium ledger projection: the latest quoted premium per stream, booked when it is bound.
CREATE TABLE ledger_quotes (
    stream_id   TEXT PRIMARY KEY,
    gross_pence INTEGER NOT NULL,
    ipt_pence   INTEGER NOT NULL
);
