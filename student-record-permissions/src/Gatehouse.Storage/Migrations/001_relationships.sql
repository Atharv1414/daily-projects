-- One row per write. Everything else points at a revision, so any past state can be read again.
CREATE TABLE store (
    id TEXT NOT NULL
) STRICT;

CREATE TABLE revisions (
    revision INTEGER PRIMARY KEY AUTOINCREMENT,
    committed_at INTEGER NOT NULL,          -- Unix milliseconds, never earlier than the revision before
    actor TEXT NOT NULL CHECK (actor <> ''),
    reason TEXT
) STRICT;

CREATE INDEX revisions_by_time ON revisions (committed_at);

CREATE TABLE schemas (
    revision INTEGER PRIMARY KEY REFERENCES revisions (revision),
    body TEXT NOT NULL
) STRICT;

-- A relationship is never updated in place: ending one fills in removed_in.
CREATE TABLE relationships (
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    relation TEXT NOT NULL,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    subject_relation TEXT NOT NULL DEFAULT '',
    expires_at INTEGER,
    added_in INTEGER NOT NULL REFERENCES revisions (revision),
    removed_in INTEGER REFERENCES revisions (revision),
    CHECK (removed_in IS NULL OR removed_in > added_in)
) STRICT;

-- At most one live copy of each fact.
CREATE UNIQUE INDEX relationships_live ON relationships
(resource_type, resource_id, relation, subject_type, subject_id, subject_relation)
WHERE removed_in IS NULL;

-- Both directions are covering, so evaluation never touches the table itself.
CREATE INDEX relationships_forward ON relationships
(resource_type, resource_id, relation, subject_type, subject_id, subject_relation, added_in, removed_in, expires_at);

CREATE INDEX relationships_backward ON relationships
(subject_type, subject_id, subject_relation, resource_type, relation, resource_id, added_in, removed_in, expires_at);

CREATE INDEX relationships_added ON relationships (added_in);

CREATE INDEX relationships_removed ON relationships (removed_in) WHERE removed_in IS NOT NULL;

CREATE TABLE idempotency_keys (
    actor TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    revision INTEGER NOT NULL REFERENCES revisions (revision),
    PRIMARY KEY (actor, idempotency_key)
) STRICT, WITHOUT ROWID;
