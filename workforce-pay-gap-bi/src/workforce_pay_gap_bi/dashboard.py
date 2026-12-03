"""Multi-page Plotly dashboard (static HTML, one folder per user) and the README charts.

Every scoped number is read through the semantic layer with the viewer's row-level
security; the statutory pay gap pages are organisation-wide by law and are only built for
users allowed to see pay."""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

from . import semantic  # noqa: E402
from .security import User, describe_scope  # noqa: E402

PALETTE = {
    "F": "#7a3e9d",
    "M": "#2a7f62",
    "Retail Operations": "#2a7f62",
    "Distribution": "#c9772b",
    "Customer Service": "#7a3e9d",
    "Technology": "#2f5d9e",
    "Corporate Services": "#8c8c3a",
    "Group": "#222222",
}
PAGES = [
    ("index.html", "Workforce"),
    ("pay-gap.html", "Gender pay gap"),
    ("attrition.html", "Attrition"),
    ("recruitment.html", "Recruitment"),
    ("definitions.html", "Definitions"),
]

CSS = """
body{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:0;color:#1d2420;
background:#f5f6f3}
header{background:#1f3b33;color:#fff;padding:14px 24px}
header h1{margin:0;font-size:20px} header p{margin:4px 0 0;opacity:.85;font-size:14px}
nav{display:flex;gap:4px;flex-wrap:wrap;padding:8px 24px;background:#fff;
border-bottom:1px solid #d9ddd6}
nav a{padding:6px 12px;border-radius:4px;color:#1f3b33;text-decoration:none;font-weight:600}
nav a[aria-current=page]{background:#1f3b33;color:#fff}
main{padding:16px 24px;max-width:1200px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.tile{background:#fff;border-radius:6px;padding:12px 14px;border-left:5px solid #2a7f62}
.tile b{display:block;font-size:26px} .tile span{color:#555;font-size:13px}
.card{background:#fff;border-radius:6px;padding:8px;margin:14px 0}
table{border-collapse:collapse;background:#fff;font-size:14px;width:100%}
th,td{padding:6px 10px;border-bottom:1px solid #e2e5df;text-align:left}
td.n{text-align:right;font-variant-numeric:tabular-nums}
.note{color:#555;font-size:13px;max-width:80ch}
"""


def _fig_html(fig: go.Figure) -> str:
    fig.update_layout(
        margin={"l": 40, "r": 20, "t": 50, "b": 40},
        template="plotly_white",
        font={"family": "system-ui"},
        height=420,
    )
    return f'<div class="card">{fig.to_html(full_html=False, include_plotlyjs=False)}</div>'


def _page(title: str, current: str, user: User, scope: list[str], body: str) -> str:
    nav = "".join(
        f'<a href="{f}"{" aria-current=page" if f == current else ""}>{label}</a>'
        for f, label in PAGES
        if f != "pay-gap.html" or user.can_see_pay
    )
    return f"""<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} | Calderbrook People Analytics</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script><style>{CSS}</style></head>
<body><header><h1>Calderbrook Group: People Analytics</h1>
<p>Viewing as {html.escape(user.name)} &middot; scope: {html.escape(", ".join(scope))}
&middot; synthetic data, invented employer</p></header><nav>{nav}</nav>
<main><h2>{html.escape(title)}</h2>{body}</main></body></html>"""


def _tiles(items: list[tuple[str, str]]) -> str:
    return (
        '<div class="tiles">'
        + "".join(
            f'<div class="tile"><b>{html.escape(v)}</b><span>{html.escape(k)}</span></div>'
            for k, v in items
        )
        + "</div>"
    )


def _table(frame: pd.DataFrame) -> str:
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in frame.columns)
    rows = []
    for r in frame.itertuples(index=False):
        cells = "".join(
            f'<td class="n">{v:,}</td>'
            if isinstance(v, int | float) and not isinstance(v, bool)
            else f"<td>{html.escape(str(v))}</td>"
            for v in r
        )
        rows.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def rolling_turnover(con: duckdb.DuckDBPyConnection, user: User) -> pd.DataFrame:
    """Twelve-month turnover per division in the user's scope, via the semantic layer."""
    heads = semantic.query(con, ["headcount"], user, by=("division",), by_month=True)
    moves = semantic.query(
        con, ["leavers", "voluntary_leavers"], user, by=("division",), by_month=True
    )
    frame = heads.merge(moves, on=["month", "division"], how="left").fillna(0)
    frame = frame.sort_values(["division", "month"])
    out = []
    for division, g in frame.groupby("division"):
        g = g.copy()
        g["turnover_12m_pct"] = 100 * g.leavers.rolling(12).sum() / g.headcount.rolling(12).mean()
        g["voluntary_12m_pct"] = (
            100 * g.voluntary_leavers.rolling(12).sum() / g.headcount.rolling(12).mean()
        )
        out.append(g.assign(division=division))
    return pd.concat(out).dropna(subset=["turnover_12m_pct"])


def build_dashboard(con: duckdb.DuckDBPyConnection, user: User, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    scope = describe_scope(con, user)
    latest = con.execute("SELECT max(month_start) FROM fact_headcount_monthly").fetchone()[0]
    written: list[Path] = []

    # ---- workforce ----------------------------------------------------------------------
    now = semantic.query(
        con, ["headcount", "fte", "pct_female", "pct_part_time"], user, start=latest, end=latest
    ).iloc[0]
    turnover = rolling_turnover(con, user)
    group_turnover = turnover[turnover.month == turnover.month.max()].assign(
        w=lambda d: d.headcount
    )
    weighted = (group_turnover.turnover_12m_pct * group_turnover.w).sum() / group_turnover.w.sum()
    tiles = _tiles(
        [
            (f"Headcount, {latest:%b %Y}", f"{int(now.headcount):,}"),
            ("Full-time equivalent", f"{now.fte:,.1f}"),
            ("Women", f"{now.pct_female:.1f}%"),
            ("Part-time", f"{now.pct_part_time:.1f}%"),
            ("12-month turnover", f"{weighted:.1f}%"),
        ]
    )
    trend = semantic.query(con, ["headcount"], user, by=("division",), by_month=True)
    fig = go.Figure()
    for division, g in trend.groupby("division"):
        fig.add_scatter(
            x=g.month,
            y=g.headcount,
            name=division,
            mode="lines",
            line={"color": PALETTE.get(division)},
        )
    fig.update_layout(title="Headcount at month end, by division")
    mix = semantic.query(con, ["headcount"], user, by=("grade", "gender"), start=latest, end=latest)
    mix_fig = go.Figure()
    for gender, label in (("F", "Women"), ("M", "Men")):
        g = mix[mix.gender == gender]
        mix_fig.add_bar(x=g.grade, y=g.headcount, name=label, marker_color=PALETTE[gender])
    mix_fig.update_layout(barmode="stack", title=f"Headcount by grade and gender, {latest:%b %Y}")
    body = tiles + _fig_html(fig) + _fig_html(mix_fig)
    written.append(
        _write(out_dir / "index.html", _page("Workforce", "index.html", user, scope, body))
    )

    # ---- pay gap (organisation-wide, pay permission) -------------------------------------
    if user.can_see_pay:
        summary = con.execute("SELECT * FROM mart_gpg_summary ORDER BY report_year").df()
        quart = con.execute("SELECT * FROM mart_gpg_quartiles ORDER BY report_year, quartile").df()
        gap_fig = go.Figure()
        gap_fig.add_scatter(
            x=summary.report_year, y=summary.mean_gap_pct, name="Mean gap", mode="lines+markers"
        )
        gap_fig.add_scatter(
            x=summary.report_year, y=summary.median_gap_pct, name="Median gap", mode="lines+markers"
        )
        gap_fig.update_layout(
            title="Gender pay gap in hourly pay (%), snapshot 5 April", xaxis={"dtick": 1}
        )
        q_fig = go.Figure()
        years = sorted(quart.report_year.unique())
        for i, year in enumerate(years):
            g = quart[quart.report_year == year]
            q_fig.add_bar(
                x=g.quartile_name,
                y=g.pct_female,
                name=f"Women {year}",
                marker_color=PALETTE["F"],
                visible=i == len(years) - 1,
            )
            q_fig.add_bar(
                x=g.quartile_name,
                y=g.pct_male,
                name=f"Men {year}",
                marker_color=PALETTE["M"],
                visible=i == len(years) - 1,
            )
        q_fig.update_layout(
            barmode="stack",
            title="Pay quartiles: share of women and men (%)",
            updatemenus=[
                {
                    "buttons": [
                        {
                            "label": str(y),
                            "method": "update",
                            "args": [{"visible": [v for yy in years for v in (yy == y, yy == y)]}],
                        }
                        for y in years
                    ],
                    "active": len(years) - 1,
                    "x": 1.0,
                    "y": 1.15,
                }
            ],
        )
        table = summary[
            [
                "report_year",
                "relevant_employees",
                "full_pay_relevant",
                "mean_gap_pct",
                "median_gap_pct",
                "bonus_mean_gap_pct",
                "bonus_median_gap_pct",
                "pct_male_bonus",
                "pct_female_bonus",
            ]
        ].rename(
            columns={
                "report_year": "Year",
                "relevant_employees": "Relevant employees",
                "full_pay_relevant": "Full-pay relevant",
                "mean_gap_pct": "Mean gap %",
                "median_gap_pct": "Median gap %",
                "bonus_mean_gap_pct": "Bonus mean gap %",
                "bonus_median_gap_pct": "Bonus median gap %",
                "pct_male_bonus": "Men paid bonus %",
                "pct_female_bonus": "Women paid bonus %",
            }
        )
        note = (
            '<p class="note">Calculated as the Equality Act 2010 (Gender Pay Gap '
            "Information) Regulations 2017 require: snapshot 5 April, ordinary pay "
            "(basic and allowances, no overtime) in the April pay period, staff on "
            "reduced pay for leave excluded from hourly figures, bonuses over the 12 "
            "months to the snapshot. Organisation-wide by law, so not filtered by scope. "
            "Employees without a recorded binary gender are counted but not placed.</p>"
        )
        body = note + _fig_html(gap_fig) + _fig_html(q_fig) + _table(table)
        written.append(
            _write(
                out_dir / "pay-gap.html", _page("Gender pay gap", "pay-gap.html", user, scope, body)
            )
        )

    # ---- attrition ------------------------------------------------------------------------
    t_fig = go.Figure()
    for division, g in turnover.groupby("division"):
        t_fig.add_scatter(
            x=g.month,
            y=g.turnover_12m_pct.round(1),
            name=division,
            mode="lines",
            line={"color": PALETTE.get(division)},
        )
    t_fig.update_layout(title="Rolling 12-month turnover (%)")
    leavers = semantic.query(
        con,
        ["leavers", "voluntary_leavers"],
        user,
        by=("division",),
        start=date(latest.year - 1, latest.month, 1),
        end=latest,
    )
    leavers["involuntary_leavers"] = leavers.leavers - leavers.voluntary_leavers
    l_fig = go.Figure()
    l_fig.add_bar(x=leavers.division, y=leavers.voluntary_leavers, name="Voluntary")
    l_fig.add_bar(x=leavers.division, y=leavers.involuntary_leavers, name="Involuntary")
    l_fig.update_layout(barmode="stack", title="Leavers in the last 12 months")
    body = _fig_html(t_fig) + _fig_html(l_fig)
    written.append(
        _write(out_dir / "attrition.html", _page("Attrition", "attrition.html", user, scope, body))
    )

    # ---- recruitment ----------------------------------------------------------------------
    funnel = semantic.query(con, ["applications", "offers"], user, by=("furthest_stage",))
    order = ["Applied", "Screened", "Interviewed", "Offered", "Accepted", "Started"]
    counts = funnel.set_index("furthest_stage").applications.reindex(order, fill_value=0)
    reached = counts[::-1].cumsum()[::-1]  # an application that got further passed earlier stages
    f_fig = go.Figure(go.Funnel(y=order, x=reached.values, textinfo="value+percent initial"))
    f_fig.update_layout(title="Recruitment funnel (all applications)")
    by_source = semantic.query(
        con, ["applications", "offer_acceptance_pct", "median_days_to_accept"], user, by=("source",)
    )
    hires = semantic.query(
        con, ["applications"], user, by=("source",), filters={"furthest_stage": ["Started"]}
    ).rename(columns={"applications": "hires"})
    by_source = by_source.merge(hires, on="source", how="left").fillna({"hires": 0})
    by_source["hires_per_1000"] = (1000 * by_source.hires / by_source.applications).round(1)
    s_fig = go.Figure(
        go.Bar(x=by_source.source, y=by_source.hires_per_1000, marker_color="#2a7f62")
    )
    s_fig.update_layout(title="Hires per 1,000 applications, by source")
    body = (
        _fig_html(f_fig)
        + _fig_html(s_fig)
        + _table(
            by_source.rename(
                columns={
                    "source": "Source",
                    "applications": "Applications",
                    "offer_acceptance_pct": "Offer acceptance %",
                    "median_days_to_accept": "Median days",
                    "hires": "Hires",
                    "hires_per_1000": "Hires per 1,000",
                }
            )
        )
    )
    written.append(
        _write(
            out_dir / "recruitment.html",
            _page("Recruitment", "recruitment.html", user, scope, body),
        )
    )

    # ---- definitions ----------------------------------------------------------------------
    written.append(
        _write(
            out_dir / "definitions.html",
            _page(
                "Metric definitions", "definitions.html", user, scope, _table(semantic.catalogue())
            ),
        )
    )
    return written


def _write(path: Path, text: str) -> Path:
    path.write_text(text)
    return path


# ---- static charts for the README -------------------------------------------------------


def _style(ax: plt.Axes, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)


def readme_charts(con: duckdb.DuckDBPyConnection, user: User, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    def save(fig: plt.Figure, name: str) -> None:
        path = out_dir / name
        fig.tight_layout()
        fig.savefig(path, dpi=110)
        plt.close(fig)
        paths.append(path)

    summary = con.execute("SELECT * FROM mart_gpg_summary ORDER BY report_year").df()
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(summary.report_year, summary.mean_gap_pct, marker="o", label="Mean", color="#2f5d9e")
    ax.plot(
        summary.report_year, summary.median_gap_pct, marker="o", label="Median", color="#c9772b"
    )
    for x, y in zip(summary.report_year, summary.mean_gap_pct, strict=True):
        ax.annotate(f"{y}%", (x, y), textcoords="offset points", xytext=(0, 7), ha="center")
    ax.set_xticks(summary.report_year)
    ax.set_ylabel("% lower hourly pay for women")
    ax.legend(frameon=False)
    _style(ax, "Gender pay gap, hourly pay (snapshot 5 April)")
    save(fig, "gpg_trend.png")

    quart = con.execute(
        "SELECT * FROM mart_gpg_quartiles WHERE report_year = 2026 ORDER BY quartile"
    ).df()
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.barh(quart.quartile_name, quart.pct_female, color=PALETTE["F"], label="Women")
    ax.barh(
        quart.quartile_name, quart.pct_male, left=quart.pct_female, color=PALETTE["M"], label="Men"
    )
    for i, r in enumerate(quart.itertuples()):
        ax.text(r.pct_female / 2, i, f"{r.pct_female}%", va="center", ha="center", color="white")
        ax.text(
            r.pct_female + r.pct_male / 2,
            i,
            f"{r.pct_male}%",
            va="center",
            ha="center",
            color="white",
        )
    ax.set_xlim(0, 100)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2)
    _style(ax, "Pay quartiles, April 2026 (lower to upper)")
    save(fig, "gpg_quartiles_2026.png")

    trend = semantic.query(con, ["headcount"], user, by=("division",), by_month=True)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for division, g in trend.groupby("division"):
        ax.plot(g.month, g.headcount, label=division, color=PALETTE[division])
    ax.legend(frameon=False, fontsize=8, ncol=2)
    _style(ax, "Headcount at month end, by division")
    save(fig, "headcount_by_division.png")

    turnover = rolling_turnover(con, user)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for division, g in turnover.groupby("division"):
        ax.plot(g.month, g.turnover_12m_pct, label=division, color=PALETTE[division])
    ax.set_ylabel("%")
    ax.legend(frameon=False, fontsize=8, ncol=2)
    _style(ax, "Rolling 12-month turnover by division")
    save(fig, "turnover_by_division.png")

    funnel = con.execute(
        "SELECT * FROM mart_recruitment_funnel WHERE division = "
        "'All divisions' AND source <> 'All sources' "
        "ORDER BY hires_per_1000_applications"
    ).df()
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.barh(funnel.source, funnel.hires_per_1000_applications, color="#2a7f62")
    for i, v in enumerate(funnel.hires_per_1000_applications):
        ax.text(v + 1, i, f"{v}", va="center")
    _style(ax, "Hires per 1,000 applications, by source")
    save(fig, "hires_by_source.png")

    mix = con.execute("""
        SELECT grade, avg(CASE WHEN gender = 'F' THEN 1.0 ELSE 0 END) * 100 AS pct_f,
               avg(CASE WHEN fte < 1 THEN 1.0 ELSE 0 END) * 100 AS pct_pt
        FROM fact_headcount_monthly
        WHERE month_start = (SELECT max(month_start) FROM fact_headcount_monthly)
        GROUP BY grade ORDER BY grade""").df()
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(mix.grade, mix.pct_f, marker="o", label="Women (%)", color=PALETTE["F"])
    ax.plot(mix.grade, mix.pct_pt, marker="s", label="Part-time (%)", color="#c9772b")
    ax.set_ylim(0, 100)
    ax.legend(frameon=False)
    _style(ax, "Women and part-time share by grade, Nov 2026")
    save(fig, "grade_mix.png")
    return paths
