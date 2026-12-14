-- Patients currently or previously on a ward. A bed holds one current patient (partial unique index).
CREATE TABLE patients (
    id TEXT PRIMARY KEY,
    ward TEXT NOT NULL,
    bed TEXT NOT NULL,
    initials TEXT NOT NULL CHECK (length(initials) BETWEEN 1 AND 4),
    scale INTEGER NOT NULL CHECK (scale IN (1, 2)),
    admitted_at TEXT NOT NULL,
    next_due_at TEXT NOT NULL,
    discharged_at TEXT
);
CREATE UNIQUE INDEX ux_patients_current_bed ON patients (ward, bed) WHERE discharged_at IS NULL;

-- The chart. Message id is the idempotency key; rows are never changed once written.
CREATE TABLE observations (
    message_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients (id),
    taken_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    source TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    vitals_json TEXT NOT NULL,
    score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 20),
    risk INTEGER NOT NULL CHECK (risk BETWEEN 0 AND 3),
    complete INTEGER NOT NULL CHECK (complete IN (0, 1)),
    was_current INTEGER NOT NULL CHECK (was_current IN (0, 1))
);
CREATE INDEX ix_observations_patient_taken ON observations (patient_id, taken_at);

CREATE TRIGGER observations_are_immutable BEFORE UPDATE ON observations
BEGIN
    SELECT RAISE(ABORT, 'observations are immutable: record a correction as a new set');
END;
CREATE TRIGGER observations_not_deleted BEFORE DELETE ON observations
BEGIN
    SELECT RAISE(ABORT, 'observations are part of the clinical record and cannot be deleted');
END;

-- Current state of each alert (one row per alert, updated as it moves).
CREATE TABLE alerts (
    id INTEGER PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients (id),
    reason TEXT NOT NULL,
    risk INTEGER NOT NULL,
    score INTEGER NOT NULL,
    tier INTEGER NOT NULL CHECK (tier BETWEEN 0 AND 4),
    status TEXT NOT NULL CHECK (status IN ('Open', 'Acknowledged', 'Resolved')),
    raised_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    escalations INTEGER NOT NULL,
    acknowledged_by TEXT,
    resolved_by TEXT,
    note TEXT,
    closed_at TEXT,
    CHECK ((status = 'Resolved') = (closed_at IS NOT NULL))
);
CREATE INDEX ix_alerts_active ON alerts (patient_id) WHERE status <> 'Resolved';

-- Every change to every alert, append-only: the audit trail a serious incident review needs.
CREATE TABLE alert_history (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL REFERENCES alerts (id),
    at TEXT NOT NULL,
    change TEXT NOT NULL,
    tier INTEGER NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TRIGGER alert_history_no_update BEFORE UPDATE ON alert_history
BEGIN
    SELECT RAISE(ABORT, 'alert_history is append-only');
END;
CREATE TRIGGER alert_history_no_delete BEFORE DELETE ON alert_history
BEGIN
    SELECT RAISE(ABORT, 'alert_history is append-only');
END;

CREATE TABLE scale_changes (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL REFERENCES patients (id),
    at TEXT NOT NULL,
    scale INTEGER NOT NULL CHECK (scale IN (1, 2)),
    changed_by TEXT NOT NULL
);
