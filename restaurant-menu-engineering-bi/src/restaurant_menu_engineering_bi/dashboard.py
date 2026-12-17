"""Interactive Plotly dashboard written as one standalone HTML file (no server needed).

Sections: KPI tiles, a monthly trend with per-site legend filtering, the menu-engineering
matrix with a site and category drop-down, channel economics, a weekday x daypart heatmap
and a table view of the matrix for accessibility and export.
"""

from __future__ import annotations

import html
from pathlib import Path

import duckdb
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from restaurant_menu_engineering_bi.menu_engineering import latest_complete_quarter
from restaurant_menu_engineering_bi.semantic import format_value, query

SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
LAYOUT = dict(
    template="plotly_white",
    font=dict(family="Inter, Segoe UI, Arial, sans-serif", size=13, color="#191919"),
    margin=dict(l=60, r=30, t=60, b=50),
    hoverlabel=dict(bgcolor="white"),
)


def kpi_tiles(con: duckdb.DuckDBPyConnection) -> list[tuple[str, str]]:
    """Headline numbers for the trading year as ``(label, formatted value)`` pairs."""
    m = ["net_sales", "gp_pct", "cm_pct", "avg_check", "comp_value"]
    row = query(con, m).iloc[0]
    k = con.execute(
        """
        SELECT (SELECT sum(labour_cost) FROM fact_labour_day) / (SELECT sum(net_sales) FROM fact_sales_line),
               (SELECT sum(net_sales) / sum(covers) FROM fact_check WHERE channel = 'DINE_IN')
        """
    ).fetchone()
    return [
        ("Net sales", format_value("net_sales", row["net_sales"])),
        ("Gross profit %", format_value("gp_pct", row["gp_pct"])),
        ("Contribution %", format_value("cm_pct", row["cm_pct"])),
        ("Labour %", f"{k[0]:.1%}"),
        ("Dine-in spend per head", f"£{k[1]:.2f}"),
        ("Comps given away", format_value("comp_value", row["comp_value"])),
    ]


def trend_figure(con: duckdb.DuckDBPyConnection) -> go.Figure:
    df = query(con, ["net_sales"], by=["month", "site"])
    fig = go.Figure()
    for i, (site, g) in enumerate(df.groupby("site")):
        fig.add_scatter(
            x=g["month"],
            y=g["net_sales"],
            name=str(site).replace("Saltmarsh ", ""),
            mode="lines+markers",
            line=dict(width=2, color=SERIES[i]),
            marker=dict(size=8),
            hovertemplate="%{x}<br>£%{y:,.0f}<extra>%{fullData.name}</extra>",
        )
    fig.update_layout(
        **LAYOUT, title="Net sales by month and site (click the legend to filter)", hovermode="x"
    )
    fig.update_yaxes(tickprefix="£", tickformat=",.0f")
    return fig


def matrix_figure(con: duckdb.DuckDBPyConnection, quarter: str) -> go.Figure:
    """One scatter per (site, category); a drop-down shows one at a time."""
    df = con.execute("SELECT * FROM v_menu_engineering WHERE year_quarter = ?", [quarter]).df()
    sites = ["All sites", *sorted(s for s in df["site_name"].unique() if s != "All sites")]
    categories = ["Mains", "Starters", "Sides", "Desserts", "Drinks"]
    fig = go.Figure()
    buttons = []
    combos = [(s, c) for s in sites for c in categories]
    for idx, (site, cat) in enumerate(combos):
        g = df[(df["site_name"] == site) & (df["category"] == cat)]
        fig.add_scatter(
            x=g["menu_mix_pct"],
            y=g["cm_per_unit"],
            text=g["item_name"],
            customdata=g[["menu_class", "units", "total_cm"]],
            mode="markers+text",
            textposition="top center",
            cliponaxis=False,
            marker=dict(size=12, color=SERIES[0], line=dict(width=2, color="white")),
            visible=idx == 0,
            name=f"{site} / {cat}",
            hovertemplate="<b>%{text}</b><br>Class: %{customdata[0]}<br>Mix %{x:.1%} · £%{y:.2f} per unit"
            "<br>Units %{customdata[1]:,} · Contribution £%{customdata[2]:,.0f}<extra></extra>",
        )
        pop = float(g["popularity_threshold"].iloc[0])
        cm = float(g["avg_cm_threshold"].iloc[0])
        shapes = [
            dict(
                type="line",
                xref="x",
                yref="paper",
                x0=pop,
                x1=pop,
                y0=0,
                y1=1,
                line=dict(dash="dash", color="#999"),
            ),
            dict(
                type="line",
                xref="paper",
                yref="y",
                x0=0,
                x1=1,
                y0=cm,
                y1=cm,
                line=dict(dash="dash", color="#999"),
            ),
        ]
        buttons.append(
            dict(
                label=f"{site.replace('Saltmarsh ', '')} · {cat}",
                method="update",
                args=[
                    {"visible": [j == idx for j in range(len(combos))]},
                    {"shapes": shapes, "title": f"Menu engineering: {cat}, {site}, {quarter}"},
                ],
            )
        )
        if idx == 0:
            fig.update_layout(shapes=shapes)
    fig.update_layout(
        **LAYOUT,
        title=f"Menu engineering: {combos[0][1]}, {combos[0][0]}, {quarter}",
        updatemenus=[dict(buttons=buttons, x=1.0, xanchor="right", y=1.15, yanchor="top")],
        showlegend=False,
        height=560,
    )
    fig.update_xaxes(title="Menu mix (share of category units)", tickformat=".0%")
    fig.update_yaxes(title="Contribution per unit (£)", tickprefix="£")
    return fig


def channel_figure(con: duckdb.DuckDBPyConnection) -> go.Figure:
    df = con.execute("SELECT * FROM v_channel_margin ORDER BY cm_pct").df()
    fig = go.Figure()
    for i, (col, label) in enumerate(
        [("cm_pct", "Contribution"), ("food_cost_pct", "Food cost"), ("commission_pct", "Commission")]
    ):
        fig.add_bar(
            y=df["channel_name"],
            x=df[col],
            name=label,
            orientation="h",
            marker=dict(color=SERIES[i], line=dict(color="white", width=2)),
            hovertemplate="%{y}<br>" + label + ": %{x:.1%}<extra></extra>",
        )
    fig.update_layout(
        **LAYOUT, barmode="stack", title="Where each £1 of net sales goes, by channel", height=340
    )
    fig.update_xaxes(tickformat=".0%", range=[0, 1])
    return fig


def heatmap_figure(con: duckdb.DuckDBPyConnection) -> go.Figure:
    df = con.execute("SELECT * FROM v_daypart_heatmap ORDER BY weekday_num").df()
    pivot = df.pivot(index="daypart", columns="weekday_name", values="avg_net_sales_per_site_day")
    order = df.drop_duplicates("weekday_num").sort_values("weekday_num")["weekday_name"].tolist()
    pivot = pivot[order]
    fig = go.Figure(
        go.Heatmap(
            z=pivot.to_numpy(),
            x=order,
            y=pivot.index.tolist(),
            colorscale=[[0, "#eaf2fc"], [1, "#0d4a91"]],
            text=[[f"£{v:,.0f}" for v in row] for row in pivot.to_numpy()],
            texttemplate="%{text}",
            hovertemplate="%{y}, %{x}<br>Avg net sales per site: £%{z:,.0f}<extra></extra>",
            xgap=2,
            ygap=2,
        )
    )
    fig.update_layout(
        **LAYOUT, title="Average net sales per site per day, by weekday and daypart", height=320
    )
    return fig


def _table(df: pd.DataFrame) -> str:
    cols = ["category", "item_name", "units", "menu_mix_pct", "cm_per_unit", "total_cm", "menu_class"]
    view = df[cols].copy()
    view["menu_mix_pct"] = view["menu_mix_pct"].map("{:.1%}".format)
    view["cm_per_unit"] = view["cm_per_unit"].map("£{:.2f}".format)
    view["total_cm"] = view["total_cm"].map("£{:,.0f}".format)
    view["units"] = view["units"].map("{:,.0f}".format)
    view.columns = ["Category", "Item", "Units", "Menu mix", "CM / unit", "Total CM", "Class"]
    return view.to_html(index=False, classes="tbl", border=0, escape=True)


def build_dashboard(con: duckdb.DuckDBPyConnection, out_path: str | Path) -> Path:
    """Write the dashboard HTML and return its path."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    quarter = latest_complete_quarter(con)
    tiles = "".join(
        f'<div class="tile"><div class="lbl">{html.escape(k)}</div>'
        f'<div class="val">{html.escape(v)}</div></div>'
        for k, v in kpi_tiles(con)
    )
    figs = [trend_figure(con), matrix_figure(con, quarter), channel_figure(con), heatmap_figure(con)]
    divs = [pio.to_html(f, full_html=False, include_plotlyjs=(i == 0)) for i, f in enumerate(figs)]
    table = _table(
        con.execute(
            "SELECT * FROM v_menu_engineering WHERE year_quarter = ? AND site_name = 'All sites' "
            "ORDER BY category, total_cm DESC",
            [quarter],
        ).df()
    )
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Saltmarsh Kitchen Group - Menu & Margin Dashboard</title>
<style>
body {{ font-family: Inter, Segoe UI, Arial, sans-serif; margin: 0; background: #f6f7f9; color: #191919; }}
header {{ background: #0d2b4e; color: #fff; padding: 20px 32px; }}
header h1 {{ margin: 0; font-size: 22px; }} header p {{ margin: 4px 0 0; color: #c9d6e6; font-size: 14px; }}
main {{ max-width: 1200px; margin: 0 auto; padding: 24px; }}
.tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }}
.tile {{ background: #fff; border-radius: 8px; padding: 14px 16px; box-shadow: 0 1px 2px #0001; }}
.lbl {{ font-size: 12px; color: #666; text-transform: uppercase; letter-spacing: .04em; }}
.val {{ font-size: 24px; font-weight: 700; margin-top: 4px; }}
.card {{ background: #fff; border-radius: 8px; margin-top: 16px; padding: 8px; box-shadow: 0 1px 2px #0001; }}
.tbl {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
.tbl th, .tbl td {{ padding: 6px 10px; border-bottom: 1px solid #eee; text-align: left; }}
.tbl th {{ background: #f0f3f7; }}
</style></head><body>
<header><h1>Saltmarsh Kitchen Group - Menu &amp; Margin Dashboard</h1>
<p>Five Kent restaurants · trading year Oct 2025 - Sep 2026 · all money ex VAT · synthetic data</p></header>
<main>
<section class="tiles">{tiles}</section>
{"".join(f'<section class="card">{d}</section>' for d in divs)}
<section class="card"><h3>Menu engineering table: all sites, {html.escape(quarter)}</h3>{table}</section>
</main></body></html>
"""
    out.write_text(page, encoding="utf-8")
    return out
