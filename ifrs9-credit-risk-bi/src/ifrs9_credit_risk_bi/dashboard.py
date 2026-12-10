"""Writes one self-contained HTML file per user. It holds only the rows that user may see, so
row-level security does not depend on the page behaving itself."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

import duckdb

from .security import USERS, User
from .semantic import METRICS
from .validation import Check

MARTS = {
    "position": "mart_position",
    "movement": "mart_movement",
    "migration": "mart_migration",
    "vintage": "mart_vintage",
    "calibration": "mart_calibration",
}
DRIVER_NOTES = [
    ("New lending", "The first allowance on loans made in the period."),
    ("Repaid", "Allowance released because the customer paid the loan off."),
    ("Balances and time", "Repayments, spending on cards and a shorter remaining life."),
    ("Stage transfers", "Moving between one year and lifetime losses, or into default."),
    ("Risk grades", "Customers scored better or worse than last time."),
    ("New model version", "The same customers measured with a new model."),
    ("Economic outlook", "New scenarios or new weights from the quarterly committee."),
    ("Overlays", "Management judgement added or removed."),
    ("Used by write-offs", "Allowance that had been held for loans now written off."),
]


def visible_rows(con: duckdb.DuckDBPyConnection, user: User, table: str) -> list[dict]:
    rule, values = user.predicate()
    cursor = con.execute(f"select * from {table} where {rule} order by all", values)
    names = [column[0] for column in cursor.description]
    rows = []
    for record in cursor.fetchall():
        row = {}
        for name, value in zip(names, record, strict=True):
            if isinstance(value, float):
                value = round(value, 2 if table != "mart_calibration" else 4)
            elif not isinstance(value, int | str):
                value = str(value) if hasattr(value, "isoformat") else int(value)
            row[name] = value
        rows.append(row)
    return rows


def payload(con: duckdb.DuckDBPyConnection, user: User, checks: list[Check]) -> dict:
    data: dict = {name: visible_rows(con, user, table) for name, table in MARTS.items()}
    seen_brands = {r["brand"] for r in data["position"]}
    seen_products = {r["product"] for r in data["position"]}
    brands = con.execute("select brand, brand_name from dim_brand order by 2").fetchall()
    products = con.execute("select product, product_name from dim_product order by 2").fetchall()
    return {
        "user": user.title,
        "brands": {k: v for k, v in brands if k in seen_brands},
        "products": {k: v for k, v in products if k in seen_products},
        **data,
        "metrics": [{"label": m.label, "meaning": m.meaning} for m in METRICS.values()],
        "drivers": DRIVER_NOTES,
        "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in checks],
    }


def compact(data: dict) -> str:
    """JSON that is safe inside a script element, with column names written once per table."""
    packed = dict(data)
    for name in MARTS:
        columns = list(data[name][0]) if data[name] else []
        packed[name] = {"columns": columns, "rows": [list(r.values()) for r in data[name]]}
    return json.dumps(packed, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")


def render(data: dict) -> str:
    here = resources.files(__package__)
    page = (here / "template.html").read_text(encoding="utf-8")
    page = page.replace("/*METRICS*/", (here / "metrics.js").read_text(encoding="utf-8"))
    return page.replace("/*DATA*/null", compact(data))


def write_dashboards(
    con: duckdb.DuckDBPyConnection, checks: list[Check], folder: Path
) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for user in USERS.values():
        path = folder / f"{user.name}.html"
        path.write_text(render(payload(con, user, checks)), encoding="utf-8")
        written.append(path)
    return written
