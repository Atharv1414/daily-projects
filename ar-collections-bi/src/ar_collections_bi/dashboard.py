"""Offline, single-file interactive credit-control dashboard (Plotly.js + a small script).

:func:`build_payload` does all the data work in Python and is unit-tested. :func:`render_html`
only embeds that payload, so the page has no server, no CDN and no credentials: it can be emailed
or put on SharePoint and still works.

The page has one "View" filter (whole business, a region, a segment or a collector). It drives the
KPI tiles, the DSO trend, the ageing chart, cash in vs invoiced, and the customer worklist, which
is the drill-down to account level.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

import duckdb
import pandas as pd
from plotly.offline import get_plotlyjs

from .charts import AGEING_RAMP
from .metrics import DIMENSIONS, KPIS, kpi_summary, members, monthly

TILE_KPIS = ("closing_ar", "dso_days", "avg_days_delinquent", "cei_pct", "overdue_pct", "over_90_pct")
WORKLIST_COLUMNS = [
    "overdue_rank",
    "account_code",
    "customer_name",
    "segment",
    "region",
    "collector_name",
    "risk_band",
    "balance",
    "overdue",
    "over_90",
    "credit_utilisation_pct",
    "weighted_days_late_6m",
    "next_action",
]


def _view_id(dimension: str, member: str) -> str:
    return "All" if dimension == "All" else f"{dimension}: {member}"


def build_payload(con: duckdb.DuckDBPyConnection) -> dict:
    """Collect everything the dashboard shows, for every view, as JSON-ready data."""
    as_of = con.execute("SELECT strftime(as_of_date, '%d %b %Y') FROM etl_batch").fetchall()[0][0]
    ageing = con.execute(
        "SELECT month_end, dimension, member, bucket_key, bucket_label, balance FROM v_ageing_monthly"
    ).df()
    buckets = ageing.drop_duplicates("bucket_key").sort_values("bucket_key")["bucket_label"].tolist()
    views: dict[str, dict] = {}
    for dimension in DIMENSIONS:
        for member in ["All"] if dimension == "All" else members(con, dimension):
            m = monthly(con, dimension, member)
            summary = kpi_summary(con, dimension, member).set_index("key")
            part = ageing[(ageing["dimension"] == dimension) & (ageing["member"] == member)]
            wide = (
                part.pivot(index="month_end", columns="bucket_label", values="balance")
                .reindex(columns=buckets)
                .fillna(0)
            )
            wide = wide.reindex(m["month_end"]).fillna(0)
            views[_view_id(dimension, member)] = {
                "dimension": dimension,
                "member": member,
                "months": pd.to_datetime(m["month_end"]).dt.strftime("%b %y").tolist(),
                "dso": m["dso_days"].tolist(),
                "best_dso": m["best_possible_dso_days"].tolist(),
                "invoiced": m["invoiced"].round(0).tolist(),
                "collected": m["collected"].round(0).tolist(),
                "ageing": {b: wide[b].round(0).tolist() for b in buckets},
                "tiles": [
                    {
                        "name": summary.loc[k, "kpi"],
                        "display": summary.loc[k, "display"],
                        "rag": summary.loc[k, "rag"],
                        "change": round(float(summary.loc[k, "change"]), 1),
                        "unit": next(x.unit for x in KPIS if x.key == k),
                        "higher_is_better": next(x.higher_is_better for x in KPIS if x.key == k),
                        "target": summary.loc[k, "target"] if pd.notna(summary.loc[k, "target"]) else None,
                    }
                    for k in TILE_KPIS
                ],
            }
    worklist = con.execute(
        f"SELECT {', '.join(WORKLIST_COLUMNS)} FROM v_customer_risk WHERE overdue > 0 ORDER BY overdue_rank"
    ).df()
    return {
        "as_of": as_of,
        "buckets": buckets,
        "bucket_colours": AGEING_RAMP,
        "dso_target": next(k.target for k in KPIS if k.key == "dso_days"),
        "views": views,
        "worklist": json.loads(worklist.to_json(orient="records")),
    }


TEMPLATE_PATH = Path(__file__).with_name("templates") / "dashboard.html"


def render_html(payload: dict, title: str = "Accounts Receivable & Collections Dashboard") -> str:
    """Embed the payload and Plotly.js into the single-file dashboard page."""
    data = json.dumps(payload, separators=(",", ":"), default=str).replace("</", "<\\/")
    page = (
        TEMPLATE_PATH.read_text(encoding="utf-8")
        .replace("__TITLE__", escape(title))
        .replace("__AS_OF__", escape(payload["as_of"]))
        .replace("__DATA__", data)
    )
    # Plotly.js goes in last so nothing inside the library is mistaken for a placeholder.
    return page.replace("__PLOTLY__", get_plotlyjs())


def write_dashboard(con: duckdb.DuckDBPyConnection, out_dir: Path) -> Path:
    """Build the payload and write ``index.html`` into ``out_dir``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "index.html"
    path.write_text(render_html(build_payload(con)), encoding="utf-8")
    return path
