CREATE TABLE investors (
    id       TEXT PRIMARY KEY CHECK (length(id) BETWEEN 1 AND 40),
    name     TEXT NOT NULL,
    adviser  TEXT NOT NULL,
    losses_brought_forward_pence INTEGER NOT NULL DEFAULT 0 CHECK (losses_brought_forward_pence >= 0)
) STRICT;

CREATE TABLE trades (
    investor    TEXT NOT NULL REFERENCES investors (id),
    id          TEXT NOT NULL,             -- broker/reference, so the same file can be loaded twice safely
    account     TEXT NOT NULL,
    wrapper     TEXT NOT NULL CHECK (wrapper IN ('General', 'Isa', 'Pension')),
    kind        TEXT NOT NULL CHECK (kind IN ('Buy', 'Sell', 'Rights')),
    security    TEXT NOT NULL,
    trade_date  TEXT NOT NULL CHECK (trade_date GLOB '????-??-??'),
    quantity    TEXT NOT NULL,             -- decimal text: SQLite has no exact decimal type
    value_pence INTEGER NOT NULL CHECK (value_pence >= 0),
    costs_pence INTEGER NOT NULL CHECK (costs_pence >= 0),
    PRIMARY KEY (investor, id)
) STRICT, WITHOUT ROWID;

-- A wrong trade is struck out with a reason, never edited or removed.
CREATE TABLE voids (
    investor TEXT NOT NULL,
    trade_id TEXT NOT NULL,
    reason   TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    voided_by TEXT NOT NULL,
    PRIMARY KEY (investor, trade_id),
    FOREIGN KEY (investor, trade_id) REFERENCES trades (investor, id)
) STRICT, WITHOUT ROWID;

CREATE TRIGGER trades_no_update BEFORE UPDATE ON trades BEGIN SELECT RAISE(ABORT, 'trades are append-only'); END;
CREATE TRIGGER trades_no_delete BEFORE DELETE ON trades BEGIN SELECT RAISE(ABORT, 'trades are append-only'); END;
CREATE TRIGGER voids_no_update BEFORE UPDATE ON voids BEGIN SELECT RAISE(ABORT, 'voids are append-only'); END;
CREATE TRIGGER voids_no_delete BEFORE DELETE ON voids BEGIN SELECT RAISE(ABORT, 'voids are append-only'); END;

CREATE TABLE corporate_actions (
    security    TEXT NOT NULL,
    action_date TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('split', 'distribution', 'capital-return')),
    new_shares  INTEGER,
    old_shares  INTEGER,
    per_share   TEXT,
    PRIMARY KEY (security, action_date, kind),
    CHECK ((kind = 'split') = (new_shares IS NOT NULL AND old_shares IS NOT NULL)),
    CHECK ((kind <> 'split') = (per_share IS NOT NULL))
) STRICT, WITHOUT ROWID;

CREATE TABLE incomes (
    investor     TEXT NOT NULL REFERENCES investors (id),
    tax_year     INTEGER NOT NULL,
    income_pence INTEGER NOT NULL CHECK (income_pence >= 0),
    PRIMARY KEY (investor, tax_year)
) STRICT, WITHOUT ROWID;
