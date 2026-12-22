"""Incremental, idempotent ELT from the depot landing zone into the DuckDB star schema.

For every business day (oldest first) the pipeline applies that day's stop-register
delta, then each depot ticket file, through these gates:

1. **Manifest** - a file name already processed is skipped, unless it was quarantined and
   the file or its control file has since changed, in which case it is tried again; a new
   name whose SHA-256 matches a loaded file is logged as a duplicate resend.
2. **Control totals** - the row count and fare total in the ``.ctl.json`` must match
   the file, otherwise it was truncated in transfer and is quarantined.
3. **Schema drift** - additive columns are recorded and ignored; breaking changes
   (missing or retyped contracted columns) quarantine the file.
4. **Row validation** - bad rows go to ``etl_rejected_row`` with a reason.
5. **Load** - in one transaction per file: dates, inferred stop members for codes the
   register has not described yet, and facts. Tickets already loaded from another file
   are rejected with a reason, never silently dropped.

Each depot keeps a watermark (latest file date loaded); reruns skip processed files by
name, and a file arriving after a later day has loaded is reported as late.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import duckdb
import pandas as pd

from .contract import detect_drift
from .validation import validate_rows

SQL_DIR = Path(__file__).resolve().parent / "sql"


@dataclass
class RunSummary:
    """What one pipeline run did."""

    days_processed: int = 0
    files_loaded: int = 0
    files_quarantined: int = 0
    files_duplicate: int = 0
    files_skipped: int = 0
    late_files: list[str] = field(default_factory=list)
    rows_loaded: int = 0
    rows_rejected: int = 0
    inferred_stops_created: int = 0
    inferred_stops_completed: int = 0
    quarantine_reasons: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def connect(db_path: Path | str) -> duckdb.DuckDBPyConnection:
    """Open the warehouse and make sure the schema and views exist."""
    con = duckdb.connect(str(db_path))
    con.execute((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    con.execute((SQL_DIR / "views.sql").read_text(encoding="utf-8"))
    return con


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def control_path_of(path: Path) -> Path:
    return path.with_suffix(".ctl.json")


def control_sha_of(path: Path) -> str | None:
    """Hash of the ticket file's control file, or None when it has not arrived."""
    ctl_path = control_path_of(path)
    return sha256_of(ctl_path) if ctl_path.exists() else None


def file_date_of(path: Path) -> date:
    """``KIR_20261205_resend.csv`` -> 2026-12-05."""
    return datetime.strptime(path.stem.split("_")[1][:8], "%Y%m%d").date()


def load_routes(con: duckdb.DuckDBPyConnection, base: Path) -> None:
    routes = pd.read_csv(base / "reference" / "routes.csv", dtype=str)
    con.register("src_routes", routes)
    con.execute(
        """
        INSERT INTO dim_route (route_id, route_name, depot)
        SELECT s.route_id, s.route_name, s.depot FROM src_routes AS s
        WHERE s.route_id NOT IN (SELECT route_id FROM dim_route)
        """
    )
    con.unregister("src_routes")


def apply_stop_delta(con: duckdb.DuckDBPyConnection, path: Path, summary: RunSummary) -> None:
    """Insert new stops and complete any inferred members the delta now describes."""
    delta = pd.read_csv(path, dtype=str, keep_default_na=False)
    if delta.empty:
        return
    con.register("src_stops", delta)
    completed = con.execute(
        """
        UPDATE dim_stop SET stop_name = s.stop_name, locality = s.locality,
               is_inferred = FALSE, completed_at = now()
        FROM src_stops AS s
        WHERE dim_stop.stop_code = s.stop_code AND dim_stop.is_inferred
        RETURNING dim_stop.stop_code
        """
    ).fetchall()
    summary.inferred_stops_completed += len(completed)
    con.execute(
        """
        INSERT INTO dim_stop (stop_code, stop_name, locality, is_inferred)
        SELECT stop_code, stop_name, locality, FALSE FROM src_stops
        WHERE stop_code NOT IN (SELECT stop_code FROM dim_stop)
        """
    )
    con.unregister("src_stops")


def _first(con: duckdb.DuckDBPyConnection, sql: str, params: list) -> tuple | None:
    """First row or None, always draining the result (DuckDB refuses new work otherwise)."""
    rows = con.execute(sql, params).fetchall()
    return rows[0] if rows else None


def _manifest(con, path, sha, status, rows_in, loaded, rejected, reason=None) -> None:
    con.execute(
        "INSERT INTO etl_file_manifest VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, now())",
        [
            path.name,
            sha,
            control_sha_of(path),
            path.parent.name,
            file_date_of(path),
            status,
            rows_in,
            loaded,
            rejected,
            reason,
        ],
    )


def _control_check(raw: pd.DataFrame, path: Path) -> str | None:
    ctl_path = control_path_of(path)
    if not ctl_path.exists():
        return "control file missing"
    ctl = json.loads(ctl_path.read_text(encoding="utf-8"))
    if ctl["row_count"] != len(raw):
        return f"control mismatch: expected {ctl['row_count']} rows, file has {len(raw)}"
    fare_col = next((c for c in ("fare_pence", "fare_gbp") if c in raw.columns), None)
    if fare_col is None:
        return None  # no fare column to total: the drift check quarantines the file
    total = round(pd.to_numeric(raw[fare_col], errors="coerce").fillna(0).sum(), 2)
    if abs(total - ctl["fare_total"]) > 0.005:
        return f"control mismatch: fare total {total} != {ctl['fare_total']}"
    return None


def _late_rejects(raw: pd.DataFrame, rows: pd.DataFrame, reasons: pd.Series | str) -> pd.DataFrame:
    """Reject rows that passed validation but failed a check against the warehouse."""
    source = raw.iloc[rows["row_number"] - 2]  # row_number is the CSV line; the header is line 1
    return pd.DataFrame(
        {
            "row_number": rows["row_number"],
            "ticket_id": rows["ticket_id"],
            "reason": reasons,
            "raw_record": [json.dumps(r) for r in source.to_dict("records")],
        }
    )


def load_ticket_file(con: duckdb.DuckDBPyConnection, path: Path, summary: RunSummary) -> str:
    """Run one ticket file through every gate; returns the manifest status."""
    sha = sha256_of(path)
    seen = _first(
        con, "SELECT status, sha256, control_sha256 FROM etl_file_manifest WHERE file_name = ?", [path.name]
    )
    if seen:
        if seen[0] != "quarantined" or seen[1:] == (sha, control_sha_of(path)):
            summary.files_skipped += 1
            return "skipped"
        # A corrected file or control file: this attempt replaces the quarantined one.
        con.execute("DELETE FROM etl_schema_change WHERE file_name = ?", [path.name])
        con.execute("DELETE FROM etl_file_manifest WHERE file_name = ?", [path.name])
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    depot, fdate = path.parent.name, file_date_of(path)

    original = _first(
        con, "SELECT file_name FROM etl_file_manifest WHERE sha256 = ? AND status = 'loaded'", [sha]
    )
    if original:
        _manifest(con, path, sha, "duplicate", len(raw), 0, 0, f"same content as {original[0]}")
        summary.files_duplicate += 1
        return "duplicate"

    def quarantine(reason: str) -> str:
        _manifest(con, path, sha, "quarantined", len(raw), 0, len(raw), reason)
        summary.files_quarantined += 1
        summary.quarantine_reasons[path.name] = reason
        return "quarantined"

    if reason := _control_check(raw, path):
        return quarantine(reason)

    drift = detect_drift(raw)
    for ch in drift.changes:
        con.execute(
            "INSERT INTO etl_schema_change VALUES (?, ?, ?, ?, ?, ?)",
            [depot, path.name, ch.change_type, ch.column, ch.detail, ch.is_breaking],
        )
    if drift.is_breaking:
        cols = ", ".join(f"{c.change_type} {c.column}" for c in drift.changes if c.is_breaking)
        return quarantine(f"breaking schema change: {cols}")

    result = validate_rows(raw, fdate, depot)
    clean = result.clean
    rejects = result.rejects
    known_routes = [r[0] for r in con.execute("SELECT route_id FROM dim_route").fetchall()]
    unknown_route = ~clean["route_id"].isin(known_routes)
    if unknown_route.any():
        late = _late_rejects(raw, clean[unknown_route], "unknown route_id")
        rejects = pd.concat([rejects, late], ignore_index=True)
        clean = clean[~unknown_route]

    con.register("src_ids", clean[["ticket_id"]])
    already = dict(
        con.execute(
            "SELECT ticket_id, source_file FROM fact_ticket_sale SEMI JOIN src_ids USING (ticket_id)"
        ).fetchall()
    )
    con.unregister("src_ids")
    repeated = clean["ticket_id"].isin(list(already))
    if repeated.any():
        extra = clean[repeated]
        late = _late_rejects(raw, extra, "ticket_id already loaded from " + extra["ticket_id"].map(already))
        rejects = pd.concat([rejects, late], ignore_index=True)
        clean = clean[~repeated]

    watermark = _first(con, "SELECT last_file_date FROM etl_watermark WHERE depot = ?", [depot])
    if watermark and fdate < watermark[0]:
        summary.late_files.append(path.name)

    con.execute("BEGIN TRANSACTION")
    try:
        con.register("src_clean", clean)
        rej = rejects.assign(file_name=path.name)[
            ["file_name", "row_number", "ticket_id", "reason", "raw_record"]
        ]
        con.register("src_rejects", rej)
        con.execute("INSERT INTO etl_rejected_row SELECT * FROM src_rejects")
        con.execute(
            """
            INSERT INTO dim_date
            SELECT DISTINCT CAST(strftime(d, '%Y%m%d') AS INTEGER), d, dayname(d), isodow(d) >= 6
            FROM (SELECT CAST(sold_at AS DATE) AS d FROM src_clean)
            WHERE CAST(strftime(d, '%Y%m%d') AS INTEGER) NOT IN (SELECT date_key FROM dim_date)
            """
        )
        inferred = con.execute(
            """
            INSERT INTO dim_stop (stop_code, stop_name, locality, is_inferred, inferred_at)
            SELECT code, 'Unknown (' || code || ')', 'Unknown', TRUE, now()
            FROM (SELECT board_stop AS code FROM src_clean UNION SELECT alight_stop FROM src_clean)
            WHERE code NOT IN (SELECT stop_code FROM dim_stop)
            RETURNING stop_code
            """
        ).fetchall()
        summary.inferred_stops_created += len(inferred)
        loaded = con.execute(
            """
            INSERT INTO fact_ticket_sale
            SELECT c.ticket_id, CAST(strftime(c.sold_at, '%Y%m%d') AS INTEGER), c.sold_at, r.route_key,
                   b.stop_key, a.stop_key, c.ticket_type, c.payment_method, c.fare_pence, ?
            FROM src_clean AS c
            JOIN dim_route AS r ON r.route_id = c.route_id
            JOIN dim_stop  AS b ON b.stop_code = c.board_stop
            JOIN dim_stop  AS a ON a.stop_code = c.alight_stop
            RETURNING ticket_id
            """,
            [path.name],
        ).fetchall()
        _manifest(con, path, sha, "loaded", len(raw), len(loaded), len(rejects))
        con.execute(
            """
            INSERT INTO etl_watermark VALUES (?, ?)
            ON CONFLICT (depot) DO UPDATE
            SET last_file_date = greatest(last_file_date, excluded.last_file_date)
            """,
            [depot, fdate],
        )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.unregister("src_clean")
        con.unregister("src_rejects")

    summary.files_loaded += 1
    summary.rows_loaded += len(loaded)
    summary.rows_rejected += len(rejects)
    return "loaded"


def run(base_dir: Path | str, db_path: Path | str, through: date | None = None) -> RunSummary:
    """Process every day in the landing zone up to and including ``through``."""
    base = Path(base_dir)
    summary = RunSummary()
    con = connect(db_path)
    try:
        load_routes(con, base)
        ticket_files = sorted((base / "landing").glob("*/*.csv"))
        days = sorted({file_date_of(p) for p in ticket_files})
        for day in days:
            if through and day > through:
                break
            stamp = day.strftime("%Y%m%d")
            stops = base / "reference" / "stops" / f"stops_{stamp}.csv"
            if stops.exists():
                apply_stop_delta(con, stops, summary)
            for path in (p for p in ticket_files if file_date_of(p) == day):
                load_ticket_file(con, path, summary)
            summary.days_processed += 1
    finally:
        con.close()
    return summary
