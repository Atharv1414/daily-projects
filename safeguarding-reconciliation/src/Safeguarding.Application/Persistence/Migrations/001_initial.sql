-- Everything is append-only. A later version of a day replaces an earlier one by having a higher number, never by an
-- UPDATE, so an auditor can always see what the firm knew and when.

CREATE TABLE files (
    id           INTEGER PRIMARY KEY,
    kind         TEXT    NOT NULL CHECK (kind IN ('statement', 'cashbook', 'ledger')),
    account      TEXT    NOT NULL DEFAULT '',
    day          TEXT    NOT NULL,
    source_id    TEXT    NOT NULL,
    sha256       TEXT    NOT NULL UNIQUE,
    lines        INTEGER NOT NULL,
    closing      INTEGER,
    imported_by  TEXT    NOT NULL,
    imported_at  TEXT    NOT NULL,
    UNIQUE (kind, account, source_id),
    CHECK ((kind = 'statement') = (closing IS NOT NULL))
) STRICT;

CREATE UNIQUE INDEX one_statement_per_day ON files (account, day) WHERE kind = 'statement';

CREATE TABLE customer_entries (
    id        INTEGER PRIMARY KEY,
    file_id   INTEGER NOT NULL REFERENCES files (id),
    entry_id  TEXT    NOT NULL UNIQUE,
    customer  TEXT    NOT NULL,
    day       TEXT    NOT NULL,
    pence     INTEGER NOT NULL CHECK (pence <> 0)
) STRICT;

CREATE INDEX customer_entries_by_day ON customer_entries (day, customer, pence);

CREATE TABLE cash_items (
    id         INTEGER PRIMARY KEY,
    file_id    INTEGER NOT NULL REFERENCES files (id),
    entry_id   TEXT    NOT NULL UNIQUE,
    account    TEXT    NOT NULL,
    day        TEXT    NOT NULL,
    booked_at  TEXT    NOT NULL,
    scheme     TEXT    NOT NULL,
    pence      INTEGER NOT NULL CHECK (pence <> 0),
    reference  TEXT    NOT NULL,
    batch      TEXT
) STRICT;

CREATE INDEX cash_items_by_day ON cash_items (day);

CREATE TABLE bank_items (
    id         INTEGER PRIMARY KEY,
    file_id    INTEGER NOT NULL REFERENCES files (id),
    bank_ref   TEXT    NOT NULL,
    account    TEXT    NOT NULL,
    day        TEXT    NOT NULL,
    scheme     TEXT    NOT NULL,
    pence      INTEGER NOT NULL CHECK (pence <> 0),
    reference  TEXT    NOT NULL,
    narrative  TEXT    NOT NULL,
    UNIQUE (account, bank_ref)
) STRICT;

CREATE INDEX bank_items_by_day ON bank_items (day);

CREATE TABLE runs (
    id                 INTEGER PRIMARY KEY,
    day                TEXT    NOT NULL,
    version            INTEGER NOT NULL,
    input_digest       TEXT    NOT NULL,
    owed               INTEGER NOT NULL,
    overdrawn          INTEGER NOT NULL,
    in_credit          INTEGER NOT NULL,
    overdrawn_count    INTEGER NOT NULL,
    cashbook_balance   INTEGER NOT NULL,
    bank_balance       INTEGER NOT NULL,
    not_banked         INTEGER NOT NULL,
    not_left           INTEGER NOT NULL,
    unexplained_in     INTEGER NOT NULL,
    unexplained_out    INTEGER NOT NULL,
    run_by             TEXT    NOT NULL,
    run_at             TEXT    NOT NULL,
    UNIQUE (day, version),
    -- The proof, enforced by the database as well as by the code.
    CHECK (cashbook_balance - not_banked - unexplained_out = bank_balance - not_left - unexplained_in)
) STRICT;

CREATE VIEW current_runs AS
SELECT r.* FROM runs AS r
WHERE r.version = (SELECT max(v.version) FROM runs AS v WHERE v.day = r.day);

CREATE TABLE match_groups (
    id            INTEGER PRIMARY KEY,
    run_id        INTEGER NOT NULL REFERENCES runs (id),
    rule          TEXT    NOT NULL,
    coincidences  REAL    NOT NULL
) STRICT;

CREATE INDEX match_groups_by_run ON match_groups (run_id);

CREATE TABLE match_items (
    group_id  INTEGER NOT NULL REFERENCES match_groups (id),
    side      TEXT    NOT NULL CHECK (side IN ('Cashbook', 'Bank')),
    item_id   INTEGER NOT NULL,
    PRIMARY KEY (side, item_id, group_id)
) STRICT, WITHOUT ROWID;

CREATE TABLE breaks (
    run_id     INTEGER NOT NULL REFERENCES runs (id),
    position   INTEGER NOT NULL,
    side       TEXT    NOT NULL,
    item_id    INTEGER NOT NULL,
    account    TEXT    NOT NULL,
    kind       TEXT    NOT NULL,
    pence      INTEGER NOT NULL,
    age_days   INTEGER NOT NULL,
    reference  TEXT    NOT NULL,
    note       TEXT    NOT NULL,
    PRIMARY KEY (run_id, position)
) STRICT, WITHOUT ROWID;

CREATE TABLE manual_matches (
    id           INTEGER PRIMARY KEY,
    reason       TEXT NOT NULL,
    proposed_by  TEXT NOT NULL,
    proposed_at  TEXT NOT NULL
) STRICT;

CREATE TABLE manual_match_items (
    match_id  INTEGER NOT NULL REFERENCES manual_matches (id),
    side      TEXT    NOT NULL CHECK (side IN ('Cashbook', 'Bank')),
    item_id   INTEGER NOT NULL,
    PRIMARY KEY (side, item_id, match_id)
) STRICT, WITHOUT ROWID;

CREATE TABLE manual_match_decisions (
    match_id    INTEGER PRIMARY KEY REFERENCES manual_matches (id),
    approved    INTEGER NOT NULL CHECK (approved IN (0, 1)),
    decided_by  TEXT    NOT NULL,
    decided_at  TEXT    NOT NULL
) STRICT;

CREATE TRIGGER two_people BEFORE INSERT ON manual_match_decisions
WHEN new.approved = 1
    AND new.decided_by = (SELECT m.proposed_by FROM manual_matches AS m WHERE m.id = new.match_id)
BEGIN SELECT raise(ABORT, 'a match must be approved by a second person'); END;

CREATE TRIGGER files_fixed BEFORE UPDATE ON files BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER files_kept BEFORE DELETE ON files BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER ledger_fixed BEFORE UPDATE ON customer_entries BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER ledger_kept BEFORE DELETE ON customer_entries BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER cash_fixed BEFORE UPDATE ON cash_items BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER cash_kept BEFORE DELETE ON cash_items BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER bank_fixed BEFORE UPDATE ON bank_items BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER bank_kept BEFORE DELETE ON bank_items BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER runs_fixed BEFORE UPDATE ON runs BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER runs_kept BEFORE DELETE ON runs BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER decisions_fixed BEFORE UPDATE ON manual_match_decisions BEGIN SELECT raise(ABORT, 'append-only'); END;
CREATE TRIGGER decisions_kept BEFORE DELETE ON manual_match_decisions BEGIN SELECT raise(ABORT, 'append-only'); END;
