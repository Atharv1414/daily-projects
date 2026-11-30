-- A retried request with the same Idempotency-Key returns the first result instead of writing twice.
CREATE TABLE processed_commands (
    command_id     TEXT PRIMARY KEY,
    stream_id      TEXT    NOT NULL,
    first_version  INTEGER NOT NULL,
    last_version   INTEGER NOT NULL,
    last_position  INTEGER NOT NULL,
    processed_at   TEXT    NOT NULL
);

-- At most one snapshot per stream; older ones are replaced. Snapshots are a cache: deleting them is always safe.
CREATE TABLE snapshots (
    stream_id       TEXT PRIMARY KEY,
    stream_version  INTEGER NOT NULL,
    schema_version  INTEGER NOT NULL,
    state           TEXT    NOT NULL CHECK (json_valid(state)),
    taken_at        TEXT    NOT NULL
);
