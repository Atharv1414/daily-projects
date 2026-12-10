"""One definition per metric.

A metric is a formula over components, and a component is an aggregate of one mart. Components
from different marts are aggregated separately and then joined on the requested dimensions
(drill-across), so a join can never multiply rows.

Balances and allowances are semi-additive: they add up over brands, products and stages but not
over months. When a query covers several months without splitting by month, they are taken at the
last one.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import duckdb
import pandas as pd

from .security import User


class MetricError(ValueError):
    """The question cannot be answered as asked."""


@dataclass(frozen=True)
class Component:
    table: str
    sql: str
    at_month_end: bool = False  # semi-additive


@dataclass(frozen=True)
class Metric:
    name: str
    label: str
    unit: str  # "£", "%", "bps", "count"
    meaning: str
    formula: str
    components: tuple[str, ...]


COMPONENTS = {
    "balance": Component("mart_position", "sum(balance)", True),
    "accounts": Component("mart_position", "sum(accounts)", True),
    "total_ecl": Component("mart_position", "sum(total_ecl)", True),
    "overlay_ecl": Component("mart_position", "sum(overlay_ecl)", True),
    "stage2_balance": Component(
        "mart_position", "coalesce(sum(balance) filter (where stage = 2), 0)", True
    ),
    "stage3_balance": Component(
        "mart_position", "coalesce(sum(balance) filter (where stage = 3), 0)", True
    ),
    "balance_30dpd": Component("mart_position", "sum(balance_30dpd)", True),
    "balance_months": Component("mart_position", "sum(balance)"),
    "charge": Component("mart_movement", "sum(impairment_charge)"),
    "written_off": Component("mart_movement", "sum(balance_written_off)"),
}

DIMENSIONS = {
    "month_end": {"mart_position", "mart_movement"},
    "brand": {"mart_position", "mart_movement"},
    "product": {"mart_position", "mart_movement"},
    "stage": {"mart_position"},
}


def _metric(name, label, unit, formula, components, meaning) -> tuple[str, Metric]:
    return name, Metric(name, label, unit, meaning, formula, tuple(components.split()))


METRICS = dict(
    [
        _metric(
            *("balance", "Loans to customers", "£", "balance", "balance"),
            "Gross carrying amount at the month end, before the allowance.",
        ),
        _metric(
            *("accounts", "Accounts", "count", "accounts", "accounts"),
            "Open accounts at the month end.",
        ),
        _metric(
            *("allowance", "Loss allowance", "£", "total_ecl", "total_ecl"),
            "Expected credit losses held against loans, including management overlays.",
        ),
        _metric(
            *("overlay", "Management overlay", "£", "overlay_ecl", "overlay_ecl"),
            "The part of the allowance added by judgement because the model misses something.",
        ),
        _metric(
            *("coverage", "Coverage", "%", "total_ecl / nullif(balance, 0)", "total_ecl balance"),
            "Loss allowance divided by loans.",
        ),
        _metric(
            *("stage2_share", "Stage 2 share", "%", "stage2_balance / nullif(balance, 0)"),
            "stage2_balance balance",
            "Share of loans whose credit risk has risen significantly since they were made.",
        ),
        _metric(
            *("stage3_share", "Stage 3 share", "%", "stage3_balance / nullif(balance, 0)"),
            "stage3_balance balance",
            "Share of loans in default, or in the three-month probation after it.",
        ),
        _metric(
            *("arrears_share", "30+ days late", "%", "balance_30dpd / nullif(balance, 0)"),
            "balance_30dpd balance",
            "Share of loans with a payment 30 or more days late.",
        ),
        _metric(
            *("impairment_charge", "Impairment charge", "£", "charge", "charge"),
            "Cost in the income statement: the rise in the allowance plus loans written off.",
        ),
        _metric(
            *("write_offs", "Loans written off", "£", "written_off", "written_off"),
            "Balances removed because recovery is no longer expected.",
        ),
        _metric(
            *("cost_of_risk", "Cost of risk", "bps", "12 * charge / nullif(balance_months, 0)"),
            "charge balance_months",
            "Impairment charge a year as a share of average month-end loans, in basis points.",
        ),
    ]
)


def _check(metrics: list[str], by: list[str]) -> list[str]:
    if not metrics:
        raise MetricError("ask for at least one metric")
    unknown = [m for m in metrics if m not in METRICS] + [d for d in by if d not in DIMENSIONS]
    if unknown:
        raise MetricError(f"unknown metric or dimension: {', '.join(unknown)}")
    needed = list(dict.fromkeys(c for m in metrics for c in METRICS[m].components))
    for dimension in by:
        for component in needed:
            if COMPONENTS[component].table not in DIMENSIONS[dimension]:
                raise MetricError(f"{component} cannot be split by {dimension}")
    return needed


def query(
    con: duckdb.DuckDBPyConnection,
    user: User,
    metrics: list[str],
    by: list[str] | None = None,
    *,
    start: date | None = None,
    end: date | None = None,
    brands: list[str] | None = None,
    products: list[str] | None = None,
) -> pd.DataFrame:
    """Answers a question as `user`. Dates are inclusive month ends."""
    by = by or []
    needed = _check(metrics, by)
    first, last = con.execute("select min(month_end), max(month_end) from dim_month").fetchone()
    start, end = start or first, min(end or last, last)
    if start > end:
        raise MetricError("the period ends before it starts")
    last_in_range = con.execute(
        "select max(month_end) from dim_month where month_end between ? and ?", [start, end]
    ).fetchone()[0]
    if last_in_range is None:
        raise MetricError("there is no month end in that period")

    rule, rule_values = user.predicate()
    groups: dict[tuple[str, bool], list[str]] = {}
    for name in needed:
        component = COMPONENTS[name]
        snapshot = component.at_month_end and "month_end" not in by
        groups.setdefault((component.table, snapshot), []).append(name)

    parts, values = [], []
    for number, ((table, snapshot), names) in enumerate(groups.items()):
        where = ["month_end between ? and ?", rule]
        values += [last_in_range if snapshot else start, last_in_range, *rule_values]
        for column, chosen in (("brand", brands), ("product", products)):
            if chosen is not None:
                where.append(f"{column} in (select unnest(?::varchar[]))")
                values.append(list(chosen))
        columns = [*by, *(f"{COMPONENTS[n].sql} as {n}" for n in names)]
        grouping = f" group by {', '.join(by)}" if by else ""
        parts.append(
            f"(select {', '.join(columns)} from {table} where {' and '.join(where)}{grouping})"
            f" as part{number}"
        )
    joined = parts[0]
    for part in parts[1:]:
        joined += f" full join {part} using ({', '.join(by)})" if by else f" cross join {part}"
    chosen = [*by, *(f"{METRICS[m].formula} as {m}" for m in metrics)]
    order = f" order by {', '.join(by)}" if by else ""
    return con.execute(f"select {', '.join(chosen)} from {joined}{order}", values).df()
