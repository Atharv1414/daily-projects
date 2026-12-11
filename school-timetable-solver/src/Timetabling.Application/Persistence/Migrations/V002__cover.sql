-- Daily cover. Re-planning a date replaces its rows in one transaction.
CREATE TABLE cover_assignments (
    school_id TEXT NOT NULL REFERENCES schools (id),
    cover_date TEXT NOT NULL,
    timetable_version INTEGER NOT NULL,
    activity_id TEXT NOT NULL,
    absent_teacher TEXT NOT NULL,
    subject TEXT NOT NULL,
    start_period INTEGER NOT NULL CHECK (start_period >= 0),
    length INTEGER NOT NULL CHECK (length BETWEEN 1 AND 3),
    cover_teacher TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('Supervisor', 'Specialist', 'Teacher', 'Supply')),
    cost INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (school_id, cover_date, activity_id, absent_teacher),
    CHECK ((kind = 'Supply') = (cover_teacher IS NULL)),
    FOREIGN KEY (school_id, timetable_version) REFERENCES timetables (school_id, version)
);

-- Nobody can be sent to two lessons that start in the same period.
CREATE UNIQUE INDEX ux_cover_one_place
ON cover_assignments (school_id, cover_date, start_period, cover_teacher)
WHERE cover_teacher IS NOT NULL;

-- Fairness query: cover done by each teacher since the start of the school year.
CREATE INDEX ix_cover_by_teacher ON cover_assignments (school_id, cover_teacher, cover_date);
