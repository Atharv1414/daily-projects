"""A small governed metrics layer over the line-grain ``v_sales`` view.

Analysts ask for metrics by name and slice them by named dimensions; the layer writes the
SQL. Names are checked against an allow-list and filter values are bound as parameters, so
user input never becomes SQL text. Every metric has one definition, used everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd


@dataclass(frozen=True)
class Metric:
    name: str
    sql: str
    fmt: str  # "gbp", "pct" or "int"
    description: str


METRICS: dict[str, Metric] = {
    m.name: m
    for m in (
        Metric("net_sales", "sum(net_sales)", "gbp", "Sales excluding 20% VAT, after comps."),
        Metric("gross_sales", "sum(gross_sales)", "gbp", "Sales including VAT, as rung on the till."),
        Metric("units", "sum(qty)", "int", "Menu items sold (including comped items)."),
        Metric(
            "food_cost", "sum(food_cost)", "gbp", "Recipe cost of items sold, at the cost valid that day."
        ),
        Metric("gross_profit", "sum(net_sales) - sum(food_cost)", "gbp", "Net sales minus food cost."),
        Metric(
            "gp_pct", "1 - sum(food_cost) / nullif(sum(net_sales), 0)", "pct", "Gross profit / net sales."
        ),
        Metric("commission", "sum(commission)", "gbp", "Delivery aggregator commission (30% of net)."),
        Metric(
            "contribution",
            "sum(contribution)",
            "gbp",
            "Net sales minus food cost minus commission: what an item earns towards overheads.",
        ),
        Metric("cm_pct", "sum(contribution) / nullif(sum(net_sales), 0)", "pct", "Contribution / net sales."),
        Metric("comp_value", "sum(comp_value)", "gbp", "Menu value (ex VAT) of items given away free."),
        Metric("checks", "count(DISTINCT check_id)", "int", "Bills with at least one valid line."),
        Metric(
            "avg_check",
            "sum(net_sales) / nullif(count(DISTINCT check_id), 0)",
            "gbp",
            "Net sales per bill.",
        ),
    )
}

DIMENSIONS: dict[str, str] = {
    "site": "site_name",
    "month": "year_month",
    "quarter": "year_quarter",
    "week": "week_start",
    "weekday": "weekday_name",
    "category": "category",
    "item": "item_name",
    "channel": "channel_name",
    "daypart": "daypart",
}


class SemanticError(ValueError):
    """Raised for an unknown metric or dimension."""


def build_query(
    metrics: list[str], by: list[str] | None = None, where: dict[str, str] | None = None
) -> tuple[str, list[str]]:
    """Return ``(sql, params)`` for the requested metrics, grouped by dimensions and filtered."""
    if not metrics:
        raise SemanticError("ask for at least one metric")
    by = by or []
    where = where or {}
    unknown_m = [m for m in metrics if m not in METRICS]
    unknown_d = [d for d in [*by, *where] if d not in DIMENSIONS]
    if unknown_m:
        raise SemanticError(f"unknown metric(s): {', '.join(unknown_m)}; choose from {', '.join(METRICS)}")
    if unknown_d:
        raise SemanticError(
            f"unknown dimension(s): {', '.join(unknown_d)}; choose from {', '.join(DIMENSIONS)}"
        )
    select = [f"{DIMENSIONS[d]} AS {d}" for d in by]
    select += [f"{METRICS[m].sql} AS {m}" for m in metrics]
    sql = f"SELECT {', '.join(select)} FROM v_sales"  # noqa: S608 - identifiers are allow-listed
    params: list[str] = []
    if where:
        sql += " WHERE " + " AND ".join(f"CAST({DIMENSIONS[d]} AS VARCHAR) = ?" for d in where)
        params = [str(v) for v in where.values()]
    if by:
        cols = ", ".join(str(i + 1) for i in range(len(by)))
        sql += f" GROUP BY {cols} ORDER BY {cols}"
    return sql, params


def query(
    con: duckdb.DuckDBPyConnection,
    metrics: list[str],
    by: list[str] | None = None,
    where: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Run a semantic query and return a DataFrame."""
    sql, params = build_query(metrics, by, where)
    return con.execute(sql, params).df()


def format_value(metric: str, value: float) -> str:
    """Format a metric value for display using its declared format."""
    fmt = METRICS[metric].fmt
    if value is None or pd.isna(value):
        return "-"
    if fmt == "pct":
        return f"{value:.1%}"
    if fmt == "int":
        return f"{int(value):,}"
    return f"£{value:,.0f}"
