"""Kasavana & Smith menu engineering: classify items and turn the matrix into actions.

An item is *popular* when its share of its category's units (menu mix) is at least 70% of
an equal share, ``0.7 / n_items``. It is *profitable* when its contribution per unit is at
least the category's unit-weighted average. The two tests give four classes:

=========  ==========  ============  =============================================
Class      Popular?    Profitable?   Usual action
=========  ==========  ============  =============================================
Star       yes         yes           Keep, protect quality, feature prominently
Plowhorse  yes         no            Re-engineer the recipe cost or nudge the price
Puzzle     no          yes           Reposition: menu placement, server upsell, rename
Dog        no          no            Remove or replace
=========  ==========  ============  =============================================
"""

from __future__ import annotations

import duckdb
import pandas as pd

ACTIONS: dict[str, str] = {
    "Star": "keep and feature: protect the recipe and the price point",
    "Plowhorse": "re-engineer: trim recipe cost or test a small price rise",
    "Puzzle": "reposition: better menu placement, staff upsell or a rename",
    "Dog": "replace or remove at the next menu change",
}
CLASSES = tuple(ACTIONS)


def classify(menu_mix_pct: float, cm_per_unit: float, n_items: int, avg_cm: float) -> str:
    """Return the menu-engineering class for one item (reference implementation of the SQL)."""
    if n_items <= 0:
        raise ValueError("n_items must be positive")
    popular = menu_mix_pct >= 0.7 / n_items
    profitable = cm_per_unit >= avg_cm
    if popular and profitable:
        return "Star"
    if popular:
        return "Plowhorse"
    if profitable:
        return "Puzzle"
    return "Dog"


def latest_complete_quarter(con: duckdb.DuckDBPyConnection) -> str:
    """Most recent calendar quarter whose last day is in the data."""
    row = con.execute(
        """
        SELECT max(year_quarter) FROM dim_date
        WHERE year_quarter IN (
            SELECT year_quarter FROM dim_date GROUP BY 1
            HAVING max(calendar_date) = last_day(date_trunc('quarter', min(calendar_date)) + INTERVAL 2 MONTH)
        )
        """
    ).fetchone()
    if row is None or row[0] is None:
        return con.execute("SELECT max(year_quarter) FROM dim_date").fetchone()[0]
    return row[0]


def matrix(
    con: duckdb.DuckDBPyConnection,
    quarter: str | None = None,
    site: str = "All sites",
    category: str | None = None,
) -> pd.DataFrame:
    """Return the menu-engineering matrix for one quarter and site (optionally one category)."""
    quarter = quarter or latest_complete_quarter(con)
    sql = "SELECT * FROM v_menu_engineering WHERE year_quarter = ? AND site_name = ?"
    params: list[str] = [quarter, site]
    if category:
        sql += " AND category = ?"
        params.append(category)
    sql += " ORDER BY category, total_cm DESC"
    return con.execute(sql, params).df()


def recommendations(df: pd.DataFrame, top_n: int = 3) -> list[str]:
    """Plain-English actions for the biggest-value items in each class."""
    out: list[str] = []
    for cls in CLASSES:
        rows = df[df["menu_class"] == cls].sort_values("units", ascending=False).head(top_n)
        if rows.empty:
            continue
        names = ", ".join(f"{r.item_name} ({r.category})" for r in rows.itertuples())
        out.append(f"{cls}s - {ACTIONS[cls]}: {names}")
    return out
