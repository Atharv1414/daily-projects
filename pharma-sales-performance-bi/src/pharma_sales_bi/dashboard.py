"""Standalone HTML dashboard: one file, works offline, filters and drill-down run in the browser.

The page embeds plotly.js and the ``v_account_month`` rows as JSON. JavaScript re-aggregates the same
additive measures the SQL views use, so every filter combination shows consistent KPIs.
"""

from __future__ import annotations

import json
from importlib.resources import files
from pathlib import Path

import duckdb
from plotly.offline import get_plotlyjs

from pharma_sales_bi.data_generator import BRAND


def dashboard_payload(con: duckdb.DuckDBPyConnection) -> dict:
    """Data embedded in the page: account-month facts, regional targets and the reporting period."""
    rows = con.execute(
        """
        SELECT month_key, month_label, account_code, account_name, region_name, segment, units,
               CAST(net_sales AS DOUBLE) AS net_sales, class_units, new_starts, stops,
               active_patients, eligible_patients, calls
        FROM v_account_month ORDER BY month_key, account_code
        """
    ).fetchall()
    cols = [
        "m", "label", "code", "name", "region", "segment", "units", "net", "cls",
        "starts", "stops", "active", "eligible", "calls",
    ]  # fmt: skip
    targets = con.execute(
        """
        SELECT t.month_key, r.region_name, CAST(t.target_net_sales AS DOUBLE)
        FROM fact_region_target AS t JOIN dim_region AS r USING (region_key) ORDER BY 1, 2
        """
    ).fetchall()
    latest, cy, last_month, py = con.execute("SELECT * FROM v_reporting_period").fetchone()
    return {
        "brand": BRAND,
        "rows": [dict(zip(cols, r, strict=True)) for r in rows],
        "targets": [{"m": m, "region": reg, "target": t} for m, reg, t in targets],
        "period": {"latest": latest, "cy": cy, "lastMonth": last_month, "py": py},
        "regions": [r[0] for r in con.execute("SELECT region_name FROM dim_region ORDER BY 1").fetchall()],
        "segments": [
            r[0] for r in con.execute("SELECT DISTINCT segment FROM dim_account ORDER BY 1").fetchall()
        ],
    }


def render_dashboard(con: duckdb.DuckDBPyConnection, out: str | Path) -> Path:
    """Write the dashboard HTML file and return its path."""
    template = files("pharma_sales_bi").joinpath("templates/dashboard.html").read_text(encoding="utf-8")
    html = template.replace("/*__PLOTLY__*/", get_plotlyjs()).replace(
        "/*__DATA__*/null", json.dumps(dashboard_payload(con), separators=(",", ":"))
    )
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return out
