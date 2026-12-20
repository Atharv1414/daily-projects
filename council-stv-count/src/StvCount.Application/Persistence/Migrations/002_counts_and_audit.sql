CREATE TABLE lot (
    contest_id INTEGER NOT NULL REFERENCES contest (id),
    fingerprint TEXT   NOT NULL,
    stage      INTEGER NOT NULL,
    purpose    TEXT    NOT NULL,
    tied       TEXT    NOT NULL,
    chosen     INTEGER NOT NULL,
    drawn_by   TEXT    NOT NULL,
    PRIMARY KEY (contest_id, fingerprint, stage, purpose)
) STRICT, WITHOUT ROWID;

CREATE TABLE count_run (
    contest_id  INTEGER NOT NULL REFERENCES contest (id),
    run_no      INTEGER NOT NULL,
    fingerprint TEXT    NOT NULL,
    record      TEXT    NOT NULL,
    complete    INTEGER NOT NULL CHECK (complete IN (0, 1)),
    run_at      TEXT    NOT NULL,
    PRIMARY KEY (contest_id, run_no)
) STRICT, WITHOUT ROWID;

-- Every entry holds the hash of the one before, so an edit anywhere breaks every hash after it.
CREATE TABLE audit (
    contest_id INTEGER NOT NULL REFERENCES contest (id),
    seq        INTEGER NOT NULL,
    at         TEXT    NOT NULL,
    actor      TEXT    NOT NULL,
    action     TEXT    NOT NULL,
    detail     TEXT    NOT NULL,
    prev_hash  TEXT    NOT NULL,
    hash       TEXT    NOT NULL,
    PRIMARY KEY (contest_id, seq)
) STRICT, WITHOUT ROWID;

CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit
BEGIN SELECT RAISE(ABORT, 'audit entries cannot be changed'); END;

CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit
BEGIN SELECT RAISE(ABORT, 'audit entries cannot be deleted'); END;

CREATE TRIGGER count_run_no_update BEFORE UPDATE ON count_run
BEGIN SELECT RAISE(ABORT, 'count runs cannot be changed'); END;

CREATE TRIGGER paper_frozen_after_declaration BEFORE UPDATE ON paper
WHEN (SELECT status FROM contest WHERE id = OLD.contest_id) = 'Declared'
BEGIN SELECT RAISE(ABORT, 'the result has been declared'); END;

CREATE TRIGGER batch_frozen_after_declaration BEFORE INSERT ON batch
WHEN (SELECT status FROM contest WHERE id = NEW.contest_id) = 'Declared'
BEGIN SELECT RAISE(ABORT, 'the result has been declared'); END;
