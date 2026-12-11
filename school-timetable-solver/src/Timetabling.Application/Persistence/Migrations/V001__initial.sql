-- Schools hold the problem as JSON plus a fingerprint, so a timetable can be tied to the exact data it was solved for.
CREATE TABLE schools (
    id TEXT PRIMARY KEY CHECK (length(id) BETWEEN 2 AND 40),
    name TEXT NOT NULL,
    problem_json TEXT NOT NULL CHECK (json_valid(problem_json)),
    fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE solve_jobs (
    id TEXT PRIMARY KEY,
    school_id TEXT NOT NULL REFERENCES schools (id),
    idempotency_key TEXT,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
    seed INTEGER NOT NULL,
    iterations INTEGER NOT NULL CHECK (iterations >= 0),
    base_version INTEGER,
    fingerprint TEXT NOT NULL,
    progress_iterations INTEGER NOT NULL DEFAULT 0,
    best_cost INTEGER,
    timetable_version INTEGER,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    UNIQUE (school_id, idempotency_key)
);

CREATE INDEX ix_solve_jobs_status ON solve_jobs (status, created_at);

-- Every solve creates a new immutable version. Only the status moves, and only forwards.
CREATE TABLE timetables (
    school_id TEXT NOT NULL REFERENCES schools (id),
    version INTEGER NOT NULL CHECK (version >= 1),
    fingerprint TEXT NOT NULL,
    based_on INTEGER,
    status TEXT NOT NULL CHECK (status IN ('draft', 'published', 'archived')),
    placements_json TEXT NOT NULL CHECK (json_valid(placements_json)),
    cost_json TEXT NOT NULL CHECK (json_valid(cost_json)),
    total_cost INTEGER NOT NULL,
    unplaced INTEGER NOT NULL CHECK (unplaced >= 0),
    moved INTEGER NOT NULL DEFAULT 0 CHECK (moved >= 0),
    job_id TEXT REFERENCES solve_jobs (id),
    created_at TEXT NOT NULL,
    published_at TEXT,
    PRIMARY KEY (school_id, version),
    CHECK (status <> 'published' OR unplaced = 0)
);

-- At most one published timetable per school, enforced by the database rather than by a check-then-write.
CREATE UNIQUE INDEX ux_timetables_one_published ON timetables (school_id) WHERE status = 'published';

CREATE TRIGGER timetables_immutable
BEFORE UPDATE OF placements_json, cost_json, total_cost, fingerprint, unplaced, moved ON timetables
BEGIN
    SELECT RAISE(ABORT, 'timetable versions are immutable');
END;

CREATE TRIGGER timetables_status_forward
BEFORE UPDATE OF status ON timetables
WHEN NOT (
    (OLD.status = 'draft' AND NEW.status IN ('published', 'archived'))
    OR (OLD.status = 'published' AND NEW.status = 'archived')
    OR OLD.status = NEW.status
)
BEGIN
    SELECT RAISE(ABORT, 'illegal timetable status change');
END;

CREATE TRIGGER timetables_keep_published
BEFORE DELETE ON timetables
WHEN OLD.status = 'published'
BEGIN
    SELECT RAISE(ABORT, 'a published timetable cannot be deleted');
END;
