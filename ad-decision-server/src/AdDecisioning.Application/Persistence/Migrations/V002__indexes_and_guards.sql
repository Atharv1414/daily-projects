CREATE INDEX ix_impressions_line ON impressions (line_item_id);
CREATE INDEX ix_decisions_household_time ON decisions (household_id, decided_at);
CREATE INDEX ix_slots_line ON decision_slots (line_item_id);

-- Billing evidence is append-only.
CREATE TRIGGER impressions_no_update BEFORE UPDATE ON impressions
BEGIN
    SELECT RAISE(ABORT, 'impressions are append-only');
END;

CREATE TRIGGER impressions_no_delete BEFORE DELETE ON impressions
BEGIN
    SELECT RAISE(ABORT, 'impressions are append-only');
END;

CREATE TRIGGER slots_no_update BEFORE UPDATE ON decision_slots
BEGIN
    SELECT RAISE(ABORT, 'decision slots are immutable');
END;
