-- Every catalogue ever published. The highest version is live; nothing here is edited or removed.
CREATE TABLE catalogue_versions (
    version      INTEGER PRIMARY KEY,
    published_at TEXT NOT NULL,
    published_by TEXT NOT NULL,
    note         TEXT NOT NULL,
    body         TEXT NOT NULL CHECK (json_valid(body))
) STRICT;

CREATE TABLE receipts (
    id                TEXT PRIMARY KEY,
    till              TEXT NOT NULL,
    idempotency_key   TEXT NOT NULL,
    request_hash      TEXT NOT NULL,
    catalogue_version INTEGER NOT NULL REFERENCES catalogue_versions (version),
    sold_at           TEXT NOT NULL,
    basket            TEXT NOT NULL CHECK (json_valid(basket)),
    receipt           TEXT NOT NULL CHECK (json_valid(receipt)),
    total_pence       INTEGER NOT NULL CHECK (total_pence >= 0),
    refunded_pence    INTEGER NOT NULL DEFAULT 0 CHECK (refunded_pence BETWEEN 0 AND total_pence),
    UNIQUE (till, idempotency_key)
) STRICT;

CREATE TABLE returns (
    id           INTEGER PRIMARY KEY,
    receipt_id   TEXT NOT NULL REFERENCES receipts (id),
    returned_at  TEXT NOT NULL,
    reason       TEXT NOT NULL,
    refund_pence INTEGER NOT NULL CHECK (refund_pence >= 0)
) STRICT;

-- The primary key is what stops one item being refunded twice, whatever the application does.
CREATE TABLE returned_items (
    receipt_id TEXT NOT NULL REFERENCES receipts (id),
    position   INTEGER NOT NULL,
    return_id  INTEGER NOT NULL REFERENCES returns (id),
    PRIMARY KEY (receipt_id, position)
) STRICT, WITHOUT ROWID;

CREATE TRIGGER catalogue_versions_no_update BEFORE UPDATE ON catalogue_versions
BEGIN SELECT RAISE(ABORT, 'published catalogues cannot be changed'); END;

CREATE TRIGGER catalogue_versions_no_delete BEFORE DELETE ON catalogue_versions
BEGIN SELECT RAISE(ABORT, 'published catalogues cannot be removed'); END;

CREATE TRIGGER receipts_only_refunds_move BEFORE UPDATE ON receipts
WHEN NEW.id IS NOT OLD.id
    OR NEW.basket IS NOT OLD.basket
    OR NEW.receipt IS NOT OLD.receipt
    OR NEW.total_pence IS NOT OLD.total_pence
    OR NEW.catalogue_version IS NOT OLD.catalogue_version
    OR NEW.refunded_pence < OLD.refunded_pence
BEGIN SELECT RAISE(ABORT, 'a receipt cannot be rewritten'); END;
