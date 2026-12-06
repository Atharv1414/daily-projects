"""The DuckDB warehouse: raw change log (bronze), current state (silver), full history (SCD2).

Every batch is applied in one DuckDB transaction together with the new checkpoint, so a crash
at any point leaves either the whole batch and its checkpoint, or neither. Re-applying a batch
is harmless: bronze ignores LSNs it already has, silver only accepts a newer LSN for a key,
and history skips versions it already holds. That is what makes delivery effectively
exactly-once on top of an at-least-once transport.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import duckdb
import pandas as pd

from .model import TABLES, ChangeEvent, IncompatibleSchemaError, Op, TableSpec

log = logging.getLogger(__name__)

_DUCK_TYPES = {"INTEGER": "BIGINT", "TEXT": "VARCHAR", "REAL": "DOUBLE", "NUMERIC": "DOUBLE"}

_CONTROL_TABLES = """
CREATE TABLE IF NOT EXISTS _checkpoint (
    name VARCHAR PRIMARY KEY, lsn BIGINT NOT NULL, updated_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS bronze_changes (
    lsn BIGINT PRIMARY KEY, txid BIGINT, tbl VARCHAR, op VARCHAR, key VARCHAR,
    before JSON, after JSON, commit_ts TIMESTAMP, redacted BOOLEAN DEFAULT false
);
CREATE TABLE IF NOT EXISTS _schema_versions (
    tbl VARCHAR, version INTEGER, columns JSON, lsn BIGINT, change VARCHAR,
    PRIMARY KEY (tbl, version)
);
CREATE TABLE IF NOT EXISTS _snapshot_progress (
    tbl VARCHAR PRIMARY KEY, last_key JSON, done BOOLEAN NOT NULL, rows_read BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS _halted (tbl VARCHAR PRIMARY KEY, reason VARCHAR, lsn BIGINT);
CREATE TABLE IF NOT EXISTS quarantine (
    lsn BIGINT, tbl VARCHAR, op VARCHAR, key VARCHAR, reason VARCHAR, payload JSON
);
CREATE TABLE IF NOT EXISTS dq_issues (
    lsn BIGINT, tbl VARCHAR, key VARCHAR, rule VARCHAR, detail VARCHAR,
    PRIMARY KEY (lsn, tbl, key, rule)
);
"""


def duck_type(sql_type: str) -> str:
    return _DUCK_TYPES.get(sql_type.upper(), "VARCHAR")


@dataclass(frozen=True)
class SchemaChange:
    added: dict[str, str]
    dropped: list[str]
    retyped: dict[str, tuple[str, str]]


class Warehouse:
    """Owns the DuckDB connection and every write to it."""

    def __init__(self, path: str = ":memory:") -> None:
        self.con = duckdb.connect(path)
        self.con.execute(_CONTROL_TABLES)
        self.schemas: dict[str, dict[str, str]] = {}
        for spec in TABLES.values():
            self.schemas[spec.name] = self._load_schema(spec)
            self._create_tables(spec)
        # Columns present in the source today (dropped columns stay in the warehouse only).
        self.live_columns: dict[str, list[str]] = {t: list(c) for t, c in self.schemas.items()}

    # -- schema registry ----------------------------------------------------------------------

    def _load_schema(self, spec: TableSpec) -> dict[str, str]:
        row = self.con.execute(
            "SELECT columns FROM _schema_versions WHERE tbl = ? ORDER BY version DESC LIMIT 1",
            [spec.name],
        ).fetchone()
        if row:
            return json.loads(row[0])
        self.con.execute(
            "INSERT INTO _schema_versions VALUES (?, 1, ?, 0, 'initial')",
            [spec.name, json.dumps(spec.columns)],
        )
        return dict(spec.columns)

    def _create_tables(self, spec: TableSpec) -> None:
        cols = self.schemas[spec.name]
        col_sql = ", ".join(f'"{c}" {duck_type(t)}' for c, t in cols.items())
        key = ", ".join(spec.key)
        self.con.execute(
            f"CREATE TABLE IF NOT EXISTS silver_{spec.name} ({col_sql}, _lsn BIGINT NOT NULL, "
            f"_deleted BOOLEAN NOT NULL, _updated_at TIMESTAMP, PRIMARY KEY ({key}))"
        )
        self.con.execute(
            f"CREATE TABLE IF NOT EXISTS hist_{spec.name} ({col_sql}, _lsn BIGINT NOT NULL, "
            f"_op VARCHAR, valid_from TIMESTAMP NOT NULL, valid_to TIMESTAMP, "
            f"is_current BOOLEAN NOT NULL, PRIMARY KEY (_lsn, {key}))"
        )

    def diff_schema(self, table: str, columns: dict[str, str]) -> SchemaChange:
        current = self.schemas[table]
        return SchemaChange(
            added={c: t for c, t in columns.items() if c not in current},
            dropped=[c for c in current if c not in columns],
            retyped={
                c: (current[c], t)
                for c, t in columns.items()
                if c in current and duck_type(current[c]) != duck_type(t)
            },
        )

    def evolve_schema(self, event: ChangeEvent) -> SchemaChange:
        """Applies a schema event. Adding columns is safe; changing a type is not."""
        assert event.after is not None
        columns: dict[str, str] = event.after["columns"]
        change = self.diff_schema(event.table, columns)
        if change.retyped:
            raise IncompatibleSchemaError(
                f"{event.table}: type change {change.retyped} needs a resnapshot"
            )
        spec = TABLES[event.table]
        if set(change.dropped) & set(spec.key):
            raise IncompatibleSchemaError(f"{event.table}: a key column was dropped")
        for column, sql_type in change.added.items():
            for prefix in ("silver_", "hist_"):
                self.con.execute(
                    f'ALTER TABLE {prefix}{event.table} ADD COLUMN "{column}" {duck_type(sql_type)}'
                )
        # Dropped columns stay in the warehouse (history keeps its meaning) but are no longer
        # expected in new row images.
        merged = {**self.schemas[event.table], **change.added}
        version = self.con.execute(
            "SELECT max(version) + 1 FROM _schema_versions WHERE tbl = ?", [event.table]
        ).fetchone()[0]
        summary = json.dumps({"added": change.added, "dropped": change.dropped})
        self.con.execute(
            "INSERT INTO _schema_versions VALUES (?, ?, ?, ?, ?)",
            [event.table, version, json.dumps(merged), event.lsn, summary],
        )
        self.schemas[event.table] = merged
        self.live_columns[event.table] = list(columns)
        log.info("schema of %s evolved to v%s: %s", event.table, version, summary)
        return change

    def unknown_columns(self, table: str, image: dict[str, Any]) -> list[str]:
        return [c for c in image if c not in self.schemas[table]]

    # -- control state ------------------------------------------------------------------------

    def checkpoint(self, name: str = "main") -> int | None:
        row = self.con.execute("SELECT lsn FROM _checkpoint WHERE name = ?", [name]).fetchone()
        return row[0] if row else None

    def halted(self) -> dict[str, str]:
        return dict(self.con.execute("SELECT tbl, reason FROM _halted").fetchall())

    def halt(self, table: str, reason: str, lsn: int) -> None:
        self.con.execute(
            "INSERT INTO _halted VALUES (?, ?, ?) ON CONFLICT DO NOTHING", [table, reason, lsn]
        )

    def snapshot_progress(self, table: str) -> tuple[tuple[Any, ...] | None, bool]:
        row = self.con.execute(
            "SELECT last_key, done FROM _snapshot_progress WHERE tbl = ?", [table]
        ).fetchone()
        if row is None:
            return None, False
        return (tuple(json.loads(row[0])) if row[0] else None), row[1]

    def reset_for_resnapshot(self, table: str, columns: dict[str, str], lsn: int) -> None:
        """Clears a halted table so a fresh snapshot can rebuild it."""
        spec = TABLES[table]
        self.con.execute("BEGIN")
        self.con.execute(f"DROP TABLE silver_{table}")
        self.con.execute(
            f"UPDATE hist_{table} SET is_current = false, valid_to = coalesce(valid_to, now()) "
            "WHERE is_current"
        )
        self.con.execute(f"ALTER TABLE hist_{table} RENAME TO hist_{table}_before_v{lsn}")
        self.con.execute("DELETE FROM _halted WHERE tbl = ?", [table])
        self.con.execute("DELETE FROM _snapshot_progress WHERE tbl = ?", [table])
        version = self.con.execute(
            "SELECT max(version) + 1 FROM _schema_versions WHERE tbl = ?", [table]
        ).fetchone()[0]
        self.con.execute(
            "INSERT INTO _schema_versions VALUES (?, ?, ?, ?, 'resnapshot')",
            [table, version, json.dumps(columns), lsn],
        )
        self.schemas[table] = dict(columns)
        self.live_columns[table] = list(columns)
        self._create_tables(spec)
        self.con.execute("COMMIT")

    # -- applying a batch ---------------------------------------------------------------------

    def apply(
        self,
        events: list[ChangeEvent],
        checkpoint_lsn: int,
        *,
        quarantined: list[tuple[ChangeEvent, str]] = (),
        dq_issues: list[tuple[ChangeEvent, str, str]] = (),
        snapshot_progress: dict[str, tuple[tuple[Any, ...] | None, bool, int]] | None = None,
    ) -> None:
        """Applies log events and snapshot rows, and moves the checkpoint, atomically."""
        con = self.con
        con.execute("BEGIN")
        try:
            log_events = [e for e in events if e.op is not Op.READ]
            if log_events:
                self._append_bronze(log_events)
            by_table: dict[str, list[ChangeEvent]] = {}
            for e in events:
                if e.op.is_row_change:
                    by_table.setdefault(e.table, []).append(e)
            for table, table_events in by_table.items():
                self._apply_table(TABLES[table], table_events)
            for e, reason in quarantined:
                con.execute(
                    "INSERT INTO quarantine VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        e.lsn,
                        e.table,
                        e.op.value,
                        e.key_json,
                        reason,
                        json.dumps({"before": e.before, "after": e.after}),
                    ],
                )
            for e, rule, detail in dq_issues:
                con.execute(
                    "INSERT INTO dq_issues VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                    [e.lsn, e.table, e.key_json, rule, detail],
                )
            for table, (last_key, done, rows) in (snapshot_progress or {}).items():
                con.execute(
                    "INSERT INTO _snapshot_progress VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (tbl) DO UPDATE "
                    "SET last_key = excluded.last_key, done = excluded.done, "
                    "rows_read = _snapshot_progress.rows_read + excluded.rows_read",
                    [table, json.dumps(list(last_key)) if last_key else None, done, rows],
                )
            con.execute(
                "INSERT INTO _checkpoint VALUES ('main', ?, now()) ON CONFLICT (name) DO UPDATE "
                "SET lsn = excluded.lsn, updated_at = excluded.updated_at "
                "WHERE excluded.lsn >= _checkpoint.lsn",
                [checkpoint_lsn],
            )
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise

    def _append_bronze(self, events: list[ChangeEvent]) -> None:
        frame = pd.DataFrame(
            {
                "lsn": [e.lsn for e in events],
                "txid": [e.txid for e in events],
                "tbl": [e.table for e in events],
                "op": [e.op.value for e in events],
                "key": [e.key_json if e.key else None for e in events],
                "before": [json.dumps(e.before) if e.before is not None else None for e in events],
                "after": [json.dumps(e.after) if e.after is not None else None for e in events],
                "commit_ts": [e.commit_ts for e in events],
            }
        )
        self.con.register("stage_bronze", frame)
        self.con.execute(
            "INSERT INTO bronze_changes (lsn, txid, tbl, op, key, before, after, commit_ts) "
            "SELECT * FROM stage_bronze ON CONFLICT DO NOTHING"
        )
        self.con.unregister("stage_bronze")

    def _stage_frame(self, spec: TableSpec, events: list[ChangeEvent]) -> pd.DataFrame:
        columns = list(self.schemas[spec.name])
        rows: list[dict[str, Any]] = []
        for e in events:
            image = dict(e.after if e.after is not None else (e.before or {}))
            if e.op is Op.DELETE and spec.erase_on_delete:
                image.update({c: None for c in spec.pii})
            row = {c: image.get(c) for c in columns}
            row.update({"_lsn": e.lsn, "_op": e.op.value, "_ts": e.commit_ts})
            rows.append(row)
        frame = pd.DataFrame(rows, columns=[*columns, "_lsn", "_op", "_ts"])
        return frame.astype(object).where(frame.notna(), None)

    def _apply_table(self, spec: TableSpec, events: list[ChangeEvent]) -> None:
        con = self.con
        t = spec.name
        cols = list(self.schemas[t])
        key = list(spec.key)
        quoted = ", ".join(f'"{c}"' for c in cols)
        cast = ", ".join(f'CAST("{c}" AS {duck_type(self.schemas[t][c])}) AS "{c}"' for c in cols)
        key_sql = ", ".join(key)
        con.register("stage_raw", self._stage_frame(spec, events))
        con.execute(
            f"CREATE OR REPLACE TEMP TABLE stage AS SELECT {cast}, CAST(_lsn AS BIGINT) AS _lsn, "
            f"CAST(_op AS VARCHAR) AS _op, CAST(_ts AS TIMESTAMP) AS _ts FROM stage_raw"
        )
        con.unregister("stage_raw")

        # Silver: the newest event per key wins, and only if it is newer than what is stored.
        updates = ", ".join(f'"{c}" = excluded."{c}"' for c in cols if c not in key)
        con.execute(
            f"INSERT INTO silver_{t} ({quoted}, _lsn, _deleted, _updated_at) "
            f"SELECT {quoted}, _lsn, _op = 'D', _ts FROM stage "
            f"QUALIFY row_number() OVER (PARTITION BY {key_sql} ORDER BY _lsn DESC) = 1 "
            f"ON CONFLICT ({key_sql}) DO UPDATE SET {updates}, _lsn = excluded._lsn, "
            f"_deleted = excluded._deleted, _updated_at = excluded._updated_at "
            f"WHERE excluded._lsn > silver_{t}._lsn"
        )

        # History (SCD2). Snapshot reads only seed history for keys it has never seen.
        join = " AND ".join(f"h.{k} = s.{k}" for k in key)
        con.execute(
            f"CREATE OR REPLACE TEMP TABLE stage_hist AS "
            f"SELECT s.* FROM stage AS s "
            f"WHERE NOT EXISTS (SELECT 1 FROM hist_{t} AS h WHERE h._lsn = s._lsn AND {join}) "
            f"AND (s._op <> 'R' OR NOT EXISTS (SELECT 1 FROM hist_{t} AS h WHERE {join}))"
        )
        con.execute(
            f"UPDATE hist_{t} AS h SET is_current = false, valid_to = s.first_ts "
            f"FROM (SELECT {key_sql}, min(_ts) AS first_ts, min(_lsn) AS first_lsn "
            f"FROM stage_hist GROUP BY {key_sql}) AS s "
            f"WHERE h.is_current AND h._lsn < s.first_lsn AND {join}"
        )
        con.execute(
            f"INSERT INTO hist_{t} ({quoted}, _lsn, _op, valid_from, valid_to, is_current) "
            f"SELECT {quoted}, _lsn, _op, _ts, next_ts, next_ts IS NULL FROM ("
            f"  SELECT *, lead(_ts) OVER (PARTITION BY {key_sql} ORDER BY _lsn) AS next_ts "
            f"  FROM stage_hist) WHERE _op <> 'D'"
        )

        # Right to erasure: remove personal data from every copy of a deleted patient.
        if spec.erase_on_delete and any(e.op is Op.DELETE for e in events):
            redact = ", ".join(f'"{c}" = NULL' for c in sorted(spec.pii))
            erased = f"SELECT {key_sql} FROM stage WHERE _op = 'D'"
            con.execute(f"UPDATE hist_{t} SET {redact} WHERE ({key_sql}) IN ({erased})")
            con.execute(
                f"UPDATE bronze_changes SET before = NULL, after = NULL, redacted = true "
                f"WHERE tbl = '{t}' AND key IN (SELECT to_json([{key_sql}])::VARCHAR FROM stage "
                f"WHERE _op = 'D')"
            )
        con.execute("DROP TABLE stage")
        con.execute("DROP TABLE stage_hist")

    # -- reading ------------------------------------------------------------------------------

    def live_rows(self, table: str) -> list[dict[str, Any]]:
        cols = self.live_columns[table]
        quoted = ", ".join(f'"{c}"' for c in cols)
        cur = self.con.execute(f"SELECT {quoted} FROM silver_{table} WHERE NOT _deleted")
        return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]

    def query(self, sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
        return self.con.execute(sql, params or []).fetchall()

    def close(self) -> None:
        self.con.close()
