-- Plans are history: once written they cannot be edited, only superseded.
CREATE TRIGGER trg_plans_immutable BEFORE UPDATE ON plans
BEGIN
    SELECT RAISE(ABORT, 'plans are immutable');
END;

CREATE TRIGGER trg_setpoints_immutable BEFORE UPDATE ON plan_setpoints
BEGIN
    SELECT RAISE(ABORT, 'plan setpoints are immutable');
END;

-- A completed session cannot be reopened or have its delivered energy rewritten.
CREATE TRIGGER trg_sessions_completed_frozen BEFORE UPDATE ON sessions
WHEN OLD.status = 'completed'
BEGIN
    SELECT RAISE(ABORT, 'completed sessions are frozen');
END;
