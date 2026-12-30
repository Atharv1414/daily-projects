-- What the investor was told, exactly as they were told it, so that a later change can be explained line by line.
CREATE TABLE filed (
    investor   TEXT NOT NULL REFERENCES investors (id),
    tax_year   INTEGER NOT NULL,
    version    INTEGER NOT NULL CHECK (version > 0),
    as_at      TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    body       TEXT NOT NULL CHECK (json_valid(body)),
    PRIMARY KEY (investor, tax_year, version)
) STRICT, WITHOUT ROWID;

CREATE TRIGGER filed_no_update BEFORE UPDATE ON filed BEGIN SELECT RAISE(ABORT, 'filed figures are append-only'); END;
CREATE TRIGGER filed_no_delete BEFORE DELETE ON filed BEGIN SELECT RAISE(ABORT, 'filed figures are append-only'); END;
