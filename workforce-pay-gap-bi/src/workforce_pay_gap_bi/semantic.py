"""A small semantic layer: named, documented metrics over the marts, queried by name with
dimensions and filters, and always through row-level security.

Every dashboard number comes from here, so a KPI has exactly one definition."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import duckdb
import pandas as pd

from .security import AccessDenied, User, predicate, scope_paths


class MetricError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    table: str
    time_column: str
    dimensions: tuple[str, ...]
    base_filter: str = "TRUE"
    semi_additive: bool = False
    """Snapshot facts (headcount) must not be summed across months: without a month
    grouping or date range, queries read the latest snapshot only."""


HEADCOUNT = Source(
    "fact_headcount_monthly",
    "month_start",
    ("division", "department", "grade", "grade_band", "gender", "age_band", "on_leave"),
    semi_additive=True,
)
MOVEMENTS = Source("fact_movements", "month_start", ("division", "grade", "gender", "movement"))
RECRUITMENT = Source(
    "fact_recruitment",
    "date_trunc('month', applied_at)",
    ("division", "source", "candidate_gender", "furthest_stage"),
)
PAY = Source(
    "fact_pay", "pay_period", ("division", "grade"), "NOT reduced_pay_leave AND hourly_rate > 0"
)


@dataclass(frozen=True)
class Metric:
    name: str
    label: str
    description: str
    source: Source
    expression: str
    unit: str = "count"
    sensitive: bool = False
    tags: tuple[str, ...] = field(default_factory=tuple)


METRICS: dict[str, Metric] = {
    m.name: m
    for m in (
        Metric(
            "headcount",
            "Headcount",
            "People employed at month end, including those on leave.",
            HEADCOUNT,
            "count(*)",
        ),
        Metric(
            "fte",
            "Full-time equivalent",
            "Sum of contracted hours / 37.5 at month end.",
            HEADCOUNT,
            "round(sum(fte), 1)",
            "fte",
        ),
        Metric(
            "pct_female",
            "Women (%)",
            "Share of headcount recorded as female.",
            HEADCOUNT,
            "round(100.0 * avg(CASE WHEN gender = 'F' THEN 1 ELSE 0 END), 1)",
            "percent",
        ),
        Metric(
            "pct_part_time",
            "Part-time (%)",
            "Share of headcount on under 37.5 hours.",
            HEADCOUNT,
            "round(100.0 * avg(CASE WHEN fte < 1 THEN 1 ELSE 0 END), 1)",
            "percent",
        ),
        Metric(
            "median_salary_fte",
            "Median FTE salary (£)",
            "Median full-time-equivalent salary at month end.",
            HEADCOUNT,
            "median(annual_salary)",
            "gbp",
            sensitive=True,
        ),
        Metric(
            "hires",
            "Hires",
            "People who started in the month.",
            MOVEMENTS,
            "count(*) FILTER (WHERE movement = 'HIRE')",
        ),
        Metric(
            "leavers",
            "Leavers",
            "People whose employment ended in the month.",
            MOVEMENTS,
            "count(*) FILTER (WHERE movement = 'TERMINATION')",
        ),
        Metric(
            "voluntary_leavers",
            "Voluntary leavers",
            "Resignations and retirements.",
            MOVEMENTS,
            "count(*) FILTER (WHERE movement = 'TERMINATION' AND voluntary)",
        ),
        Metric(
            "promotions",
            "Promotions",
            "Moves up at least one grade.",
            MOVEMENTS,
            "count(*) FILTER (WHERE movement = 'PROMOTION')",
        ),
        Metric("applications", "Applications", "Applications received.", RECRUITMENT, "count(*)"),
        Metric(
            "offers",
            "Offers",
            "Applications that reached an offer.",
            RECRUITMENT,
            "count(offered_at)",
        ),
        Metric(
            "offer_acceptance_pct",
            "Offer acceptance (%)",
            "Accepted offers / offers made.",
            RECRUITMENT,
            "round(100.0 * count(accepted_at) / nullif(count(offered_at), 0), 1)",
            "percent",
        ),
        Metric(
            "median_days_to_accept",
            "Median days to hire",
            "Days from opening a requisition to a candidate accepting.",
            RECRUITMENT,
            "median(days_to_accept)",
            "days",
        ),
        Metric(
            "median_hourly_pay",
            "Median hourly pay (£)",
            "Median ordinary hourly pay, excluding anyone on reduced pay for leave.",
            PAY,
            "round(median(hourly_rate), 2)",
            "gbp",
            sensitive=True,
        ),
    )
}


def query(
    con: duckdb.DuckDBPyConnection,
    metrics: list[str],
    user: User,
    by: tuple[str, ...] = (),
    filters: dict[str, list[str]] | None = None,
    start: date | None = None,
    end: date | None = None,
    by_month: bool = False,
) -> pd.DataFrame:
    """SELECT <metrics> FROM their shared source, grouped by `by`, filtered and secured."""
    if not metrics:
        raise MetricError("ask for at least one metric")
    unknown = [m for m in metrics if m not in METRICS]
    if unknown:
        raise MetricError(f"unknown metric(s): {', '.join(unknown)}")
    chosen = [METRICS[m] for m in metrics]
    source = chosen[0].source
    if any(m.source is not source for m in chosen):
        raise MetricError("metrics from different fact tables cannot be combined in one query")
    if any(m.sensitive for m in chosen) and not user.can_see_pay:
        raise AccessDenied(f"{user.user_id} may not see pay metrics")
    filters = filters or {}
    for dim in (*by, *filters):
        if dim not in source.dimensions:
            raise MetricError(f"'{dim}' is not a dimension of {source.table}")

    where = [source.base_filter]
    params: list = []
    clause, scope = predicate(scope_paths(con, user))
    where.append(clause)
    params.extend(scope)
    for dim, values in filters.items():
        if not values:
            raise MetricError(f"filter on '{dim}' has no values")
        where.append(f"{dim} IN ({', '.join('?' for _ in values)})")
        params.extend(values)
    if source.semi_additive and not by_month and start is None and end is None:
        where.append(
            f"{source.time_column} = (SELECT max({source.time_column}) FROM {source.table})"
        )
    if start is not None:
        where.append(f"{source.time_column} >= ?")
        params.append(start)
    if end is not None:
        where.append(f"{source.time_column} <= ?")
        params.append(end)

    groups = [f"{source.time_column} AS month"] if by_month else []
    groups += list(by)
    select = groups + [f"{m.expression} AS {m.name}" for m in chosen]
    sql = f"SELECT {', '.join(select)} FROM {source.table} WHERE {' AND '.join(where)}"
    if groups:
        positions = ", ".join(str(i + 1) for i in range(len(groups)))
        sql += f" GROUP BY {positions} ORDER BY {positions}"
    return con.execute(sql, params).df()


def catalogue() -> pd.DataFrame:
    """The metric dictionary, for the README and the dashboard's definitions page."""
    return pd.DataFrame(
        [
            {
                "metric": m.name,
                "label": m.label,
                "unit": m.unit,
                "source": m.source.table,
                "definition": m.description,
                "pay data": "yes" if m.sensitive else "",
            }
            for m in METRICS.values()
        ]
    )
