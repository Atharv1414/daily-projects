"""Plain-text run and warehouse reports built from the reporting views."""

from __future__ import annotations

import duckdb


def _table(con: duckdb.DuckDBPyConnection, sql: str) -> str:
    rel = con.sql(sql)
    cols = rel.columns
    rows = [[str(v) for v in r] for r in rel.fetchall()]
    widths = [max(len(c), *(len(r[i]) for r in rows)) if rows else len(c) for i, c in enumerate(cols)]
    line = "  ".join(c.ljust(w) for c, w in zip(cols, widths, strict=True))
    out = [line, "  ".join("-" * w for w in widths)]
    out += ["  ".join(v.ljust(w) for v, w in zip(r, widths, strict=True)) for r in rows]
    return "\n".join(out)


def warehouse_report(con: duckdb.DuckDBPyConnection) -> str:
    """Summarise file health, rejects, schema changes, stops and revenue."""
    sections = [
        ("File health by depot", "SELECT * FROM vw_file_health ORDER BY depot"),
        (
            "Quarantined and duplicate files",
            "SELECT file_name, status, reason FROM etl_file_manifest "
            "WHERE status <> 'loaded' ORDER BY file_name",
        ),
        (
            "Rejected rows by reason",
            "SELECT reason, COUNT(*) AS rows FROM etl_rejected_row "
            "GROUP BY reason ORDER BY rows DESC, reason",
        ),
        (
            "Schema changes",
            "SELECT depot, change_type, column_name, is_breaking, COUNT(*) AS files "
            "FROM etl_schema_change GROUP BY ALL ORDER BY depot, column_name",
        ),
        (
            "Late-arriving stops",
            "SELECT stop_code, stop_name, is_inferred, (completed_at IS NOT NULL) AS completed "
            "FROM dim_stop WHERE inferred_at IS NOT NULL ORDER BY stop_code",
        ),
        (
            "Revenue by depot",
            "SELECT depot, SUM(tickets) AS tickets, ROUND(SUM(revenue_gbp), 2) AS revenue_gbp "
            "FROM vw_daily_route_revenue GROUP BY depot ORDER BY depot",
        ),
        ("Payment mix", "SELECT * FROM vw_payment_mix ORDER BY tickets DESC"),
    ]
    return "\n\n".join(f"== {title} ==\n{_table(con, sql)}" for title, sql in sections)
