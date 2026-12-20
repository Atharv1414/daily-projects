CREATE TABLE contest (
    id              INTEGER PRIMARY KEY,
    council         TEXT    NOT NULL,
    ward            TEXT    NOT NULL,
    seats           INTEGER NOT NULL CHECK (seats BETWEEN 1 AND 5),
    verified_papers INTEGER NOT NULL CHECK (verified_papers > 0),
    status          TEXT    NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'Declared')),
    created_at      TEXT    NOT NULL,
    UNIQUE (council, ward)
) STRICT;

CREATE TABLE candidate (
    contest_id INTEGER NOT NULL REFERENCES contest (id),
    position   INTEGER NOT NULL CHECK (position >= 0),
    name       TEXT    NOT NULL,
    party      TEXT    NOT NULL,
    PRIMARY KEY (contest_id, position),
    UNIQUE (contest_id, name)
) STRICT, WITHOUT ROWID;

CREATE TABLE batch (
    contest_id   INTEGER NOT NULL REFERENCES contest (id),
    batch_no     INTEGER NOT NULL,
    papers       INTEGER NOT NULL CHECK (papers > 0),
    content_hash TEXT    NOT NULL,
    received_at  TEXT    NOT NULL,
    PRIMARY KEY (contest_id, batch_no)
) STRICT, WITHOUT ROWID;

-- The primary key is what stops one paper being counted twice, whichever batch it turns up in.
CREATE TABLE paper (
    contest_id INTEGER NOT NULL,
    paper_no   TEXT    NOT NULL,
    batch_no   INTEGER NOT NULL,
    marks      TEXT    NOT NULL,
    status     TEXT    NOT NULL CHECK (status IN ('Valid', 'Doubtful', 'Escalated', 'Rejected')),
    ranking    TEXT,
    ground     TEXT,
    reason     TEXT,
    truncated  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (contest_id, paper_no),
    FOREIGN KEY (contest_id, batch_no) REFERENCES batch (contest_id, batch_no),
    CHECK ((status = 'Valid') = (ranking IS NOT NULL)),
    CHECK (status <> 'Rejected' OR ground IS NOT NULL)
) STRICT, WITHOUT ROWID;

CREATE INDEX ix_paper_unsettled ON paper (contest_id, status) WHERE status IN ('Doubtful', 'Escalated');

CREATE TABLE ruling (
    contest_id INTEGER NOT NULL,
    paper_no   TEXT    NOT NULL,
    official   TEXT    NOT NULL,
    ranking    TEXT,
    ground     TEXT,
    ruled_at   TEXT    NOT NULL,
    PRIMARY KEY (contest_id, paper_no, official),
    FOREIGN KEY (contest_id, paper_no) REFERENCES paper (contest_id, paper_no),
    CHECK ((ranking IS NULL) <> (ground IS NULL))
) STRICT, WITHOUT ROWID;
