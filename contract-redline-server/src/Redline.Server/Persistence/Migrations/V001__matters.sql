CREATE TABLE matters (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE participants (
    matter_id TEXT NOT NULL REFERENCES matters (id),
    user_name TEXT NOT NULL,
    party TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('Viewer', 'Drafter', 'Approver')),
    PRIMARY KEY (matter_id, user_name)
) STRICT, WITHOUT ROWID;

-- One replica number per person and device. Replica 0 wrote the original draft.
CREATE TABLE replicas (
    matter_id TEXT NOT NULL REFERENCES matters (id),
    replica INTEGER NOT NULL CHECK (replica >= 1),
    user_name TEXT NOT NULL,
    device TEXT NOT NULL,
    PRIMARY KEY (matter_id, replica),
    UNIQUE (matter_id, user_name, device)
) STRICT, WITHOUT ROWID;

-- The contract is this log. Everything else is worked out from it.
CREATE TABLE ops (
    matter_id TEXT NOT NULL REFERENCES matters (id),
    seq INTEGER NOT NULL,
    replica INTEGER NOT NULL,
    counter INTEGER NOT NULL,
    last_counter INTEGER NOT NULL CHECK (last_counter >= counter),
    author TEXT NOT NULL,
    received_at TEXT NOT NULL,
    body TEXT NOT NULL,
    hash TEXT NOT NULL,
    PRIMARY KEY (matter_id, seq),
    UNIQUE (matter_id, replica, counter)
) STRICT, WITHOUT ROWID;

CREATE TRIGGER ops_no_update BEFORE UPDATE ON ops
BEGIN SELECT RAISE (ABORT, 'the operation log is append-only'); END;

CREATE TRIGGER ops_no_delete BEFORE DELETE ON ops
BEGIN SELECT RAISE (ABORT, 'the operation log is append-only'); END;

CREATE TABLE versions (
    matter_id TEXT NOT NULL REFERENCES matters (id),
    number INTEGER NOT NULL,
    label TEXT NOT NULL,
    through_seq INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    issued_by TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    PRIMARY KEY (matter_id, number)
) STRICT, WITHOUT ROWID;
