CREATE TABLE participant (
    id             TEXT PRIMARY KEY,
    centre         TEXT NOT NULL,
    donor_blood    TEXT NOT NULL CHECK (donor_blood IN ('O', 'A', 'B', 'AB')),
    donor_tissue   TEXT NOT NULL,
    donor_age      INTEGER NOT NULL CHECK (donor_age BETWEEN 18 AND 100),
    patient_blood  TEXT CHECK (patient_blood IN ('O', 'A', 'B', 'AB')),
    patient_tissue TEXT,
    antibodies     TEXT,
    sensitisation  INTEGER CHECK (sensitisation BETWEEN 0 AND 100),
    previous_runs  INTEGER NOT NULL DEFAULT 0,
    status         TEXT NOT NULL DEFAULT 'waiting'
                   CHECK (status IN ('waiting', 'paused', 'matched', 'done', 'withdrawn')),
    -- a pair has all of the patient columns, an altruistic donor has none of them
    CHECK ((patient_blood IS NULL) = (patient_tissue IS NULL)
       AND (patient_blood IS NULL) = (antibodies IS NULL)
       AND (patient_blood IS NULL) = (sensitisation IS NULL))
) STRICT;

CREATE TABLE ruled_out (
    donor_entry   TEXT NOT NULL REFERENCES participant (id),
    patient_entry TEXT NOT NULL REFERENCES participant (id),
    PRIMARY KEY (donor_entry, patient_entry)
) STRICT, WITHOUT ROWID;

CREATE TABLE matching_run (
    id          INTEGER PRIMARY KEY,
    created_at  TEXT NOT NULL,
    created_by  TEXT NOT NULL,
    pool        TEXT NOT NULL,
    certificate TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'closed'))
) STRICT;

-- Two runs at once could promise the same kidney twice.
CREATE UNIQUE INDEX one_open_run ON matching_run (state) WHERE state = 'open';

CREATE TABLE exchange (
    id       INTEGER PRIMARY KEY,
    run_id   INTEGER NOT NULL REFERENCES matching_run (id),
    planned  TEXT NOT NULL,
    current  TEXT NOT NULL,
    state    TEXT NOT NULL DEFAULT 'proposed' CHECK (state IN ('proposed', 'reduced', 'done', 'failed')),
    version  INTEGER NOT NULL DEFAULT 1
) STRICT;

CREATE INDEX exchange_by_run ON exchange (run_id);

CREATE TABLE audit (
    id     INTEGER PRIMARY KEY,
    at     TEXT NOT NULL,
    who    TEXT NOT NULL,
    action TEXT NOT NULL,
    about  TEXT NOT NULL,
    detail TEXT NOT NULL
) STRICT;

CREATE TRIGGER audit_keeps_rows BEFORE DELETE ON audit
BEGIN SELECT RAISE (ABORT, 'the audit trail cannot be deleted'); END;

CREATE TRIGGER audit_keeps_values BEFORE UPDATE ON audit
BEGIN SELECT RAISE (ABORT, 'the audit trail cannot be changed'); END;

CREATE TRIGGER run_evidence_is_fixed BEFORE UPDATE OF pool, certificate ON matching_run
BEGIN SELECT RAISE (ABORT, 'the evidence for a run cannot be changed'); END;
