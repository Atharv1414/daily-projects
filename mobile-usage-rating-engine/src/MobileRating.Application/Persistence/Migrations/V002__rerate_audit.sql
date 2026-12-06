-- Every re-rate of an open cycle is audited: which subscriber, which cycle, why, and how many records were replayed.
CREATE TABLE rerate_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    msisdn TEXT NOT NULL,
    cycle TEXT NOT NULL,
    reason TEXT NOT NULL,
    records INTEGER NOT NULL,
    at TEXT NOT NULL
);

CREATE INDEX ix_rerate_subscriber ON rerate_log (msisdn, cycle);

-- Bills are not mutable once issued.
CREATE TRIGGER bills_no_update BEFORE UPDATE ON bills
BEGIN
    SELECT RAISE(ABORT, 'bills are immutable once issued');
END;
