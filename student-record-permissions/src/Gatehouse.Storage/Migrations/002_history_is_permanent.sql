-- "Who could see this on 3 March?" is only worth asking if history cannot be edited.
CREATE TRIGGER revisions_no_update BEFORE UPDATE ON revisions
BEGIN SELECT RAISE(ABORT, 'history is permanent'); END;

CREATE TRIGGER revisions_no_delete BEFORE DELETE ON revisions
BEGIN SELECT RAISE(ABORT, 'history is permanent'); END;

CREATE TRIGGER schemas_no_update BEFORE UPDATE ON schemas
BEGIN SELECT RAISE(ABORT, 'history is permanent'); END;

CREATE TRIGGER schemas_no_delete BEFORE DELETE ON schemas
BEGIN SELECT RAISE(ABORT, 'history is permanent'); END;

CREATE TRIGGER relationships_no_delete BEFORE DELETE ON relationships
BEGIN SELECT RAISE(ABORT, 'history is permanent'); END;

-- The one change allowed is to end a relationship that is still live.
CREATE TRIGGER relationships_only_end BEFORE UPDATE ON relationships
WHEN old.removed_in IS NOT NULL
    OR new.removed_in IS NULL
    OR new.resource_type IS NOT old.resource_type
    OR new.resource_id IS NOT old.resource_id
    OR new.relation IS NOT old.relation
    OR new.subject_type IS NOT old.subject_type
    OR new.subject_id IS NOT old.subject_id
    OR new.subject_relation IS NOT old.subject_relation
    OR new.expires_at IS NOT old.expires_at
    OR new.added_in IS NOT old.added_in
BEGIN SELECT RAISE(ABORT, 'history is permanent'); END;
