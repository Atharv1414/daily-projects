"""KPI queries over the views and the plain-English findings used in the README and the brief."""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd

from pharma_sales_bi.warehouse import query


@dataclass(frozen=True)
class NationalKpis:
    """Headline year-to-date KPIs for the UK."""

    period_label: str
    net_sales_ytd: float
    net_sales_growth: float
    target_attainment: float
    market_share: float
    penetration: float
    new_starts: int
    stops: int
    calls_per_eligible_patient: float


def region_scorecard(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """YTD KPIs by region, best target attainment first."""
    return query(con, "SELECT * FROM v_kpi_region_ytd")


def account_scorecard(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """YTD KPIs by hospital account."""
    return query(con, "SELECT * FROM v_account_scorecard")


def segment_summary(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Eligible patients, starts and calls by account segment."""
    return query(con, "SELECT * FROM v_segment_summary")


def monthly_trend(con: duckdb.DuckDBPyConnection, region: str = "UK total") -> pd.DataFrame:
    """Monthly trend for one region, or the UK total."""
    return con.execute(
        "SELECT * FROM v_monthly_trend WHERE region_name = ? ORDER BY month_key", [region]
    ).df()


def national_kpis(con: duckdb.DuckDBPyConnection) -> NationalKpis:
    """Sum the regional scorecard into UK headline KPIs (ratios recomputed, never averaged)."""
    r = region_scorecard(con)
    label = con.execute(
        "SELECT 'Jan-' || strftime(make_date(cy, last_month, 1), '%b %Y') FROM v_reporting_period"
    ).fetchone()[0]
    class_units = r["class_units_ytd"].sum()
    return NationalKpis(
        period_label=label,
        net_sales_ytd=float(r["net_sales_ytd"].sum()),
        net_sales_growth=float(r["net_sales_ytd"].sum() / r["net_sales_pytd"].sum() - 1),
        target_attainment=float(r["net_sales_ytd"].sum() / r["target_net_sales_ytd"].sum()),
        market_share=float(r["units_ytd"].sum() / class_units),
        penetration=float(r["active_patients"].sum() / r["eligible_patients"].sum()),
        new_starts=int(r["new_starts_ytd"].sum()),
        stops=int(r["stops_ytd"].sum()),
        calls_per_eligible_patient=float(r["calls_ytd"].sum() / r["eligible_patients"].sum()),
    )


def _change(before: float, after: float, fmt: str) -> str:
    """Describe a move in words that match the printed figures: rose, fell or held."""
    a, b = format(before, fmt), format(after, fmt)
    if a == b:
        return f"held at {a}"
    return f"{'rose' if after > before else 'fell'} from {a} to {b}"


def findings(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Data-driven findings for the brand lead, each with its numbers."""
    k = national_kpis(con)
    r = region_scorecard(con).set_index("region_name")
    a = account_scorecard(con)
    s = segment_summary(con).set_index("segment")
    out = [
        f"UK net sales {k.period_label} are £{k.net_sales_ytd / 1e6:.2f}m, {k.net_sales_growth:+.1%} on last "
        f"year and {k.target_attainment:.1%} of target; market share {k.market_share:.1%}, "
        f"penetration {k.penetration:.1%} of eligible patients."
    ]
    worst = r["target_attainment"].idxmin()
    trend = monthly_trend(con, worst)
    year = trend["month_key"].max() // 100
    q1 = trend[trend["month_key"].between(year * 100 + 1, year * 100 + 3)]
    recent = trend.tail(3)
    q1_share = q1["units"].sum() / q1["class_units"].sum()
    recent_share = recent["units"].sum() / recent["class_units"].sum()
    share = _change(q1_share, recent_share, ".1%")
    starts = _change(q1["new_starts"].mean(), recent["new_starts"].mean(), ".0f")
    out.append(
        f"{worst} is the weakest region at {r.loc[worst, 'target_attainment']:.1%} of target: "
        f"between Q1 and the last three months, market share {share} and new starts per month {starts}."
    )
    best = r["target_attainment"].idxmax()
    top = a[a["region_name"] == best].sort_values("share_change_pts", ascending=False).iloc[0]
    out.append(
        f"{best} leads at {r.loc[best, 'target_attainment']:.1%} of target, driven by {top['account_name']}: "
        f"share {top['share_change_pts'] * 100:+.1f} points since Q1 with {int(top['new_starts_ytd'])} "
        "new starts year to date."
    )
    hi_calls = r["calls_per_eligible_patient"].idxmax()
    out.append(
        f"{hi_calls} has the most calls per eligible patient "
        f"({r.loc[hi_calls, 'calls_per_eligible_patient']:.2f} vs {k.calls_per_eligible_patient:.2f} UK) "
        f"with penetration of {r.loc[hi_calls, 'penetration']:.1%} (UK {k.penetration:.1%}) and "
        f"{r.loc[hi_calls, 'starts_per_10_calls']:.1f} starts per 10 calls."
    )
    dgh = s.loc["District general"]
    out.append(
        f"District general hospitals hold {dgh['share_of_eligible']:.0%} of eligible patients but only "
        f"{dgh['share_of_starts']:.0%} of new starts and {dgh['share_of_calls']:.0%} of calls; "
        f"penetration is {dgh['penetration']:.1%}."
    )
    churn = a.sort_values("net_patient_adds").iloc[0]
    out.append(
        f"{churn['account_name']} ({churn['region_name']}) has the largest net patient loss: "
        f"{int(churn['stops_ytd'])} stops against {int(churn['new_starts_ytd'])} new starts YTD "
        f"(net {int(churn['net_patient_adds']):+d})."
    )
    return out
