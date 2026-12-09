-- Every change to an item's demand, supply or stock is logged by trigger, so a net-change run can
-- ask "which items changed since the last plan?" without the application having to remember.
CREATE TABLE input_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    item        TEXT NOT NULL,
    source      TEXT NOT NULL,
    changed_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TRIGGER trg_demands_insert AFTER INSERT ON demands
BEGIN
    INSERT INTO input_changes (item, source) VALUES (NEW.item, 'demand');
END;

CREATE TRIGGER trg_demands_update AFTER UPDATE ON demands
BEGIN
    INSERT INTO input_changes (item, source) VALUES (OLD.item, 'demand');
    INSERT INTO input_changes (item, source) VALUES (NEW.item, 'demand');
END;

CREATE TRIGGER trg_demands_delete AFTER DELETE ON demands
BEGIN
    INSERT INTO input_changes (item, source) VALUES (OLD.item, 'demand');
END;

CREATE TRIGGER trg_receipts_insert AFTER INSERT ON receipts
BEGIN
    INSERT INTO input_changes (item, source) VALUES (NEW.item, 'receipt');
END;

CREATE TRIGGER trg_receipts_update AFTER UPDATE ON receipts
BEGIN
    INSERT INTO input_changes (item, source) VALUES (NEW.item, 'receipt');
END;

CREATE TRIGGER trg_receipts_delete AFTER DELETE ON receipts
BEGIN
    INSERT INTO input_changes (item, source) VALUES (OLD.item, 'receipt');
END;

-- Stock moves are net-change inputs; planning parameters are not (they change the BOM fingerprint and force a full run).
CREATE TRIGGER trg_items_stock AFTER UPDATE OF on_hand, allocated ON items
BEGIN
    INSERT INTO input_changes (item, source) VALUES (NEW.code, 'stock');
END;
