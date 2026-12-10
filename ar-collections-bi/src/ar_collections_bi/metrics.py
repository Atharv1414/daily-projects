"""Semantic layer: the governed KPI catalogue, targets and RAG rules.

Every KPI reads one column of ``v_ar_kpi_monthly``. The dashboard, the CLI and
``docs/KPI_DEFINITIONS.md`` all come from :data:`KPIS`, so a definition cannot drift between them.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd

DIMENSIONS = ("All", "Region", "Segment", "Collector")


@dataclass(frozen=True)
class Kpi:
    """One governed KPI with its target and RAG thresholds.

    Attributes:
        key: Column in ``v_ar_kpi_monthly``.
        name: Display name.
        unit: ``"days"``, ``"pct"`` or ``"gbp"``.
        definition: Plain-English definition for the KPI catalogue.
        formula: Calculation as written in the SQL view.
        target: Green threshold, or ``None`` for an untargeted volume measure.
        amber: Amber threshold (between target and red).
        higher_is_better: Direction of good performance.
    """

    key: str
    name: str
    unit: str
    definition: str
    formula: str
    target: float | None = None
    amber: float | None = None
    higher_is_better: bool = False

    def rag(self, value: float | None) -> str:
        """Return ``green``, ``amber``, ``red`` or ``none`` (no target / no value)."""
        if self.target is None or value is None or pd.isna(value):
            return "none"
        amber = self.amber if self.amber is not None else self.target
        if self.higher_is_better:
            if value >= self.target:
                return "green"
            return "amber" if value >= amber else "red"
        if value <= self.target:
            return "green"
        return "amber" if value <= amber else "red"

    def format(self, value: float | None) -> str:
        """Format a value in this KPI's unit."""
        if value is None or pd.isna(value):
            return "n/a"
        if self.unit == "gbp":
            return f"£{value / 1e6:,.2f}m" if abs(value) >= 1e6 else f"£{value / 1e3:,.0f}k"
        if self.unit == "pct":
            return f"{value:.1f}%"
        return f"{value:.1f} days"


KPIS: tuple[Kpi, ...] = (
    Kpi(
        "closing_ar",
        "Accounts receivable",
        "gbp",
        "Total unpaid invoice balances at month end, after cash received and write-offs.",
        "SUM(balance) at month end",
    ),
    Kpi(
        "collected",
        "Cash collected",
        "gbp",
        "Customer receipts allocated to invoices during the month.",
        "SUM(fact_payment.amount) in month",
    ),
    Kpi(
        "dso_days",
        "DSO (3-month)",
        "days",
        "Days sales outstanding: how many days of recent credit sales are still unpaid.",
        "closing AR / invoiced in last 3 months x days in those 3 months",
        target=58.0,
        amber=62.0,
    ),
    Kpi(
        "avg_days_delinquent",
        "Average days delinquent",
        "days",
        "The part of DSO caused by late payment: DSO minus best possible DSO (current AR only).",
        "DSO - (current AR / invoiced in last 3 months x days)",
        target=12.0,
        amber=15.0,
    ),
    Kpi(
        "cei_pct",
        "Collection effectiveness (CEI)",
        "pct",
        "Share of the collectable balance (opening AR plus new invoices, less what is not yet due) "
        "that was cleared in the month.",
        "(opening AR + invoiced - closing AR) / (opening AR + invoiced - current AR) x 100",
        target=72.0,
        amber=68.0,
        higher_is_better=True,
    ),
    Kpi(
        "overdue_pct",
        "Overdue AR %",
        "pct",
        "Share of month-end AR that is past its due date.",
        "SUM(balance WHERE days past due > 0) / SUM(balance) x 100",
        target=20.0,
        amber=25.0,
    ),
    Kpi(
        "over_90_pct",
        "AR over 90 days %",
        "pct",
        "Share of month-end AR more than 90 days past due: the main bad-debt risk.",
        "SUM(balance WHERE days past due > 90) / SUM(balance) x 100",
        target=1.0,
        amber=2.0,
    ),
    Kpi(
        "disputed_pct",
        "Disputed AR %",
        "pct",
        "Share of month-end AR on invoices the customer has disputed.",
        "SUM(balance WHERE invoice disputed) / SUM(balance) x 100",
        target=7.0,
        amber=10.0,
    ),
)

KPI_BY_KEY = {k.key: k for k in KPIS}


def monthly(con: duckdb.DuckDBPyConnection, dimension: str = "All", member: str = "All") -> pd.DataFrame:
    """Monthly KPI rows for one slice, oldest first."""
    if dimension not in DIMENSIONS:
        raise ValueError(f"dimension must be one of {DIMENSIONS}, got {dimension!r}")
    frame = con.execute(
        "SELECT * FROM v_ar_kpi_monthly WHERE dimension = ? AND member = ? ORDER BY month_end",
        [dimension, member],
    ).df()
    if frame.empty:
        raise ValueError(f"no data for {dimension} = {member!r}")
    return frame


def kpi_summary(con: duckdb.DuckDBPyConnection, dimension: str = "All", member: str = "All") -> pd.DataFrame:
    """Latest month KPIs for one slice with the previous month, change, target and RAG status."""
    frame = monthly(con, dimension, member)
    latest, previous = frame.iloc[-1], frame.iloc[-2]
    rows = []
    for kpi in KPIS:
        value, prior = float(latest[kpi.key]), float(previous[kpi.key])
        rows.append(
            {
                "kpi": kpi.name,
                "key": kpi.key,
                "month": latest["month_label"],
                "value": value,
                "previous": prior,
                "change": value - prior,
                "target": kpi.target,
                "rag": kpi.rag(value),
                "display": kpi.format(value),
            }
        )
    return pd.DataFrame(rows)


def members(con: duckdb.DuckDBPyConnection, dimension: str) -> list[str]:
    """Members available for a dimension, alphabetically."""
    rows = con.execute(
        "SELECT DISTINCT member FROM v_ar_kpi_monthly WHERE dimension = ? ORDER BY member", [dimension]
    ).fetchall()
    return [r[0] for r in rows]


def kpi_catalogue_markdown() -> str:
    """Render the KPI catalogue as Markdown (written to docs/KPI_DEFINITIONS.md)."""
    lines = [
        "# KPI definitions",
        "",
        "Generated from `src/ar_collections_bi/metrics.py` by `ar-bi docs`. Do not edit by hand.",
        "",
        "All KPIs are calculated at month end in `sql/views/02_v_ar_kpi_monthly.sql` after rolling up "
        "the customer-month fact, so every slice (region, segment, collector) is value-weighted.",
        "",
        "| KPI | Definition | Formula | Green | Amber | Better |",
        "|---|---|---|---|---|---|",
    ]
    for k in KPIS:
        green = "-" if k.target is None else f"{'≥' if k.higher_is_better else '≤'} {k.target:g}"
        amber = "-" if k.amber is None else f"{'≥' if k.higher_is_better else '≤'} {k.amber:g}"
        better = "-" if k.target is None else ("higher" if k.higher_is_better else "lower")
        lines.append(f"| {k.name} | {k.definition} | `{k.formula}` | {green} | {amber} | {better} |")
    lines += [
        "",
        "Anything worse than amber is red. Units: days, percent, or pounds sterling.",
        "",
        "## Notes",
        "",
        "- **DSO** uses the 3-month average-sales method, so a single big invoicing month does not "
        "swing it. Days are the actual calendar days in the three months.",
        "- **Best possible DSO** counts only balances that are not yet due. It is what DSO would be "
        "if every customer paid exactly on terms; the gap is **average days delinquent**.",
        "- **CEI** treats write-offs as cleared balance, which is the standard definition; write-offs "
        "are reported separately so they cannot hide inside a good CEI.",
        "- Ageing buckets come from `dim_ageing_bucket` (Current, 1-30, 31-60, 61-90, 90+ days past "
        "due) joined on a range, so changing a band is a data change, not a code change.",
        "",
    ]
    return "\n".join(lines)
