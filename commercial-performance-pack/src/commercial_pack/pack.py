"""The monthly pack: an Excel workbook with live formulas, three charts and written commentary."""

from __future__ import annotations

import calendar
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.formatting.rule import FormulaRule  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from commercial_pack import analysis as A  # noqa: E402
from commercial_pack.data import TERRITORIES, Dataset  # noqa: E402

HEAD = PatternFill("solid", fgColor="1F2A44")
HFONT = Font(color="FFFFFF", bold=True)
BOLD = Font(bold=True)
TOP = Border(top=Side(style="thin", color="1F2A44"))
GBP, PCT = "£#,##0;[Red]-£#,##0", "0.0%"
RAG_FILL = {"Green": "D5F0DF", "Amber": "FCEBC4", "Red": "F8D3CF"}


def _header(ws, row: int, labels: list[str]) -> None:
    for j, lab in enumerate(labels, start=1):
        c = ws.cell(row=row, column=j, value=lab)
        c.fill, c.font = HEAD, HFONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 30


def _rag_rules(ws, col: str, first: int, last: int) -> None:
    rng = f"{col}{first}:{col}{last}"
    for word, colour in RAG_FILL.items():
        ws.conditional_formatting.add(
            rng, FormulaRule(formula=[f'{col}{first}="{word}"'], fill=PatternFill("solid", fgColor=colour))
        )


def _summary_sheet(wb: Workbook, name: str, items: list[str], field: str, label: str, month: int) -> None:
    """Actual / budget / prior year by SUMIFS over the Data sheet, then variance, %, growth and RAG."""
    ws = wb.create_sheet(name)
    ws["A1"] = f"{label} performance, year to date {calendar.month_name[month]}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "All figures in GBP. Ireland converted at actual monthly rates (actuals) and the budget rate (budget)."
    ws["A2"].font = Font(italic=True, color="5F6670")
    _header(ws, 4, [label, "Actual", "Budget", "Prior year", "vs budget", "% of budget", "Growth vs PY", "RAG"])
    col = {"brand": "D", "territory": "C"}[field]
    for i, item in enumerate(items, start=5):
        ws.cell(row=i, column=1, value=item)
        for j, kind in ((2, "Actual"), (3, "Budget"), (4, "Prior year")):
            ws.cell(
                row=i, column=j, value=f'=SUMIFS(Data!$H:$H,Data!$A:$A,"{kind}",Data!${col}:${col},$A{i})'
            ).number_format = GBP
        ws.cell(row=i, column=5, value=f"=B{i}-C{i}").number_format = GBP
        ws.cell(row=i, column=6, value=f"=IF(C{i}=0,0,B{i}/C{i})").number_format = PCT
        ws.cell(row=i, column=7, value=f"=IF(D{i}=0,0,B{i}/D{i}-1)").number_format = PCT
        ws.cell(row=i, column=8, value=f'=IF(F{i}>=1,"Green",IF(F{i}>=0.95,"Amber","Red"))')
    t = 5 + len(items)
    ws.cell(row=t, column=1, value="Total").font = BOLD
    for j in (2, 3, 4, 5):
        L = get_column_letter(j)
        c = ws.cell(row=t, column=j, value=f"=SUM({L}5:{L}{t - 1})")
        c.number_format, c.font, c.border = GBP, BOLD, TOP
    ws.cell(row=t, column=6, value=f"=IF(C{t}=0,0,B{t}/C{t})").number_format = PCT
    ws.cell(row=t, column=7, value=f"=IF(D{t}=0,0,B{t}/D{t}-1)").number_format = PCT
    ws.cell(row=t, column=8, value=f'=IF(F{t}>=1,"Green",IF(F{t}>=0.95,"Amber","Red"))')
    for c in range(1, 9):
        ws.cell(row=t, column=c).border = TOP
    _rag_rules(ws, "H", 5, t)
    ws.column_dimensions["A"].width = 26
    for L in "BCDEFGH":
        ws.column_dimensions[L].width = 15
    ws.freeze_panes = "B5"


def workbook(ds: Dataset, month: int, path: Path) -> Path:
    act, bud, py, issues = A.prepare(ds, month)
    wb = Workbook()
    cover = wb.active
    cover.title = "Cover"

    # Data sheet first in logic, last in order: every formula reads from it.
    rows = []
    for kind, d in (("Actual", act), ("Budget", bud), ("Prior year", py)):
        for r in d.itertuples(index=False):
            rows.append((kind, r.month, r.territory, r.brand, r.pack, r.currency, r.units, round(r.sales_gbp, 2)))
    data = pd.DataFrame(rows, columns=["type", "month", "territory", "brand", "pack", "currency", "units", "sales_gbp"])

    _summary_sheet(wb, "Brands", sorted(act["brand"].unique()), "brand", "Brand", month)
    _summary_sheet(wb, "Territories", list(TERRITORIES), "territory", "Territory", month)

    # Bridge: values from the analysis, actual rebuilt by formula so the effects visibly add up.
    br = A.bridge(act, bud)
    ws = wb.create_sheet("Bridge")
    ws["A1"] = "Budget to actual: what explains the gap"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = (
        "Volume: more or fewer packs than budget. Mix: a different split between packs. Price: a different "
        "net price. FX: the euro rate versus budget (Ireland only)."
    )
    ws["A2"].font = Font(italic=True, color="5F6670")
    _header(ws, 4, ["Brand", "Budget", "Volume", "Mix", "Price", "FX", "Actual", "Actual (data)", "Difference"])
    for i, (brand, r) in enumerate(br.iterrows(), start=5):
        ws.cell(row=i, column=1, value=brand)
        for j, key in enumerate(("budget", "volume", "mix", "price", "fx"), start=2):
            ws.cell(row=i, column=j, value=round(float(r[key]), 2)).number_format = GBP
        ws.cell(row=i, column=7, value=f"=SUM(B{i}:F{i})").number_format = GBP
        ws.cell(row=i, column=8, value=f"=Brands!B{list(br.index).index(brand) + 5}").number_format = GBP
        ws.cell(row=i, column=9, value=f"=ROUND(G{i}-H{i},0)").number_format = GBP
    t = 5 + len(br)
    ws.cell(row=t, column=1, value="Total").font = BOLD
    for j in range(2, 10):
        L = get_column_letter(j)
        c = ws.cell(row=t, column=j, value=f"=SUM({L}5:{L}{t - 1})")
        c.number_format, c.font, c.border = GBP, BOLD, TOP
    ws.column_dimensions["A"].width = 14
    for j in range(2, 10):
        ws.column_dimensions[get_column_letter(j)].width = 14

    # Monthly trend: values.
    ws = wb.create_sheet("Monthly")
    ws["A1"] = "Monthly sales, actual vs budget (GBP)"
    ws["A1"].font = Font(bold=True, size=14)
    m_act = act.groupby(["month", "brand"])["sales_gbp"].sum().unstack()
    m_bud = bud.groupby(["month", "brand"])["sales_gbp"].sum().unstack()
    labels = ["Month"] + [f"{b} actual" for b in m_act.columns] + [f"{b} budget" for b in m_bud.columns]
    _header(ws, 3, labels)
    for i, mth in enumerate(m_act.index, start=4):
        ws.cell(row=i, column=1, value=calendar.month_abbr[mth])
        vals = list(m_act.loc[mth]) + list(m_bud.loc[mth])
        for j, v in enumerate(vals, start=2):
            ws.cell(row=i, column=j, value=round(float(v), 2)).number_format = GBP
    for j in range(1, len(labels) + 1):
        ws.column_dimensions[get_column_letter(j)].width = 16

    ws = wb.create_sheet("Data issues")
    ws["A1"] = "Data checks on this month's export"
    ws["A1"].font = Font(bold=True, size=14)
    _header(ws, 3, ["Check", "Rows", "Action taken"])
    for i, iss in enumerate(issues, start=4):
        ws.cell(row=i, column=1, value=iss.check)
        ws.cell(row=i, column=2, value=iss.rows)
        ws.cell(row=i, column=3, value=iss.action)
    ws.column_dimensions["A"].width = 36
    ws.column_dimensions["C"].width = 44

    ws = wb.create_sheet("Data")
    _header(ws, 1, list(data.columns))
    for i, r in enumerate(data.itertuples(index=False), start=2):
        for j, v in enumerate(r, start=1):
            ws.cell(row=i, column=j, value=v.item() if hasattr(v, "item") else v)
    ws.auto_filter.ref = f"A1:H{len(data) + 1}"
    ws.freeze_panes = "A2"

    # Cover: headline KPIs as formulas over the Brands sheet.
    n = len(act["brand"].unique()) + 5
    cover["A1"] = "UK & Ireland commercial performance pack"
    cover["A1"].font = Font(bold=True, size=16)
    cover["A2"] = f"Year to date {calendar.month_name[month]} · fictional company and data, for illustration"
    cover["A2"].font = Font(italic=True, color="5F6670")
    kpis = [
        ("Net sales, actual", f"=Brands!B{n}", GBP),
        ("Budget", f"=Brands!C{n}", GBP),
        ("vs budget", f"=Brands!E{n}", GBP),
        ("% of budget", f"=Brands!F{n}", PCT),
        ("Growth vs prior year", f"=Brands!G{n}", PCT),
        ("Status", f"=Brands!H{n}", None),
    ]
    for i, (k, f, fmt) in enumerate(kpis, start=4):
        cover.cell(row=i, column=1, value=k).font = BOLD
        c = cover.cell(row=i, column=2, value=f)
        if fmt:
            c.number_format = fmt
    _rag_rules(cover, "B", 9, 9)
    cover["A11"] = "Sheets"
    cover["A11"].font = BOLD
    for i, (s, d) in enumerate(
        (
            ("Brands", "brand totals vs budget and prior year"),
            ("Territories", "the same by territory"),
            ("Bridge", "budget-to-actual bridge: volume, mix, price, FX"),
            ("Monthly", "monthly actual vs budget"),
            ("Data issues", "what was fixed in the export, and how"),
            ("Data", "every row the formulas read"),
        ),
        start=12,
    ):
        cover.cell(row=i, column=1, value=s)
        cover.cell(row=i, column=2, value=d)
    cover.column_dimensions["A"].width = 26
    cover.column_dimensions["B"].width = 52
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ------------------------------------------------------------------------------------------------ charts

INK, MUTED = "#1f2a44", "#5f6670"


def _style(ax, title: str, subtitle: str) -> None:
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=22)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9.5, color=MUTED)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=9)


def charts(ds: Dataset, month: int, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    act, bud, py, _ = A.prepare(ds, month)
    paths = []

    br = A.bridge(act, bud).sum()
    steps = [
        ("Budget", br["budget"]),
        ("Volume", br["volume"]),
        ("Mix", br["mix"]),
        ("Price", br["price"]),
        ("FX", br["fx"]),
        ("Actual", br["actual"]),
    ]
    fig, ax = plt.subplots(figsize=(9.5, 5))
    running = 0.0
    for i, (lab, v) in enumerate(steps):
        if lab in ("Budget", "Actual"):
            ax.bar(i, v / 1e6, color=INK)
            running = v
            ax.text(i, v / 1e6 + 0.15, f"£{v / 1e6:.2f}m", ha="center", fontsize=9, color=INK)
        else:
            colour = "#1a8f5a" if v >= 0 else "#c0392b"
            ax.bar(i, v / 1e6, bottom=running / 1e6, color=colour)
            ax.text(
                i,
                (running + max(v, 0)) / 1e6 + 0.15,
                f"{'+' if v >= 0 else '−'}£{abs(v) / 1e3:,.0f}k",
                ha="center",
                fontsize=9,
                color=colour,
            )
            running += v
    ax.set_xticks(range(len(steps)), [s for s, _ in steps])
    lo = min(br["budget"], br["actual"]) / 1e6
    ax.set_ylim(lo * 0.9, max(br["budget"], br["actual"]) / 1e6 * 1.05)
    _style(
        ax,
        "Volume growth more than covered the adverse pack mix",
        f"Budget to actual net sales, year to date {calendar.month_name[month]} (£m)",
    )
    fig.tight_layout()
    paths.append(out / "bridge.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    t = A.summary(act, bud, py, ["territory"]).sort_values("pct_budget")
    fig, ax = plt.subplots(figsize=(9.5, 5))
    colours = {"Green": "#1a8f5a", "Amber": "#d4a017", "Red": "#c0392b"}
    ax.barh([TERRITORIES[c][0] for c in t.index], (t["pct_budget"] - 1) * 100, color=[colours[r] for r in t["rag"]])
    ax.axvline(0, color=INK, lw=1)
    ax.axvline(-5, color=MUTED, lw=0.8, ls=":")
    _style(
        ax,
        "Scotland is the only territory more than 5% behind budget",
        "Net sales vs budget, year to date (%) · dotted line = red threshold",
    )
    fig.tight_layout()
    paths.append(out / "territories.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=False)
    for ax, brand in zip(axes, sorted(act["brand"].unique()), strict=True):
        a = act[act["brand"] == brand].groupby("month")["sales_gbp"].sum() / 1e3
        b = bud[bud["brand"] == brand].groupby("month")["sales_gbp"].sum() / 1e3
        ax.plot(b.index, b.values, color=MUTED, ls="--", lw=1.4, label="Budget")
        ax.plot(a.index, a.values, color=INK, lw=2.2, label="Actual")
        ax.set_title(brand, loc="left", fontsize=11, fontweight="bold", color=INK)
        ax.set_xticks(range(1, month + 1), [calendar.month_abbr[m][0] for m in range(1, month + 1)])
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=8)
    axes[0].set_ylabel("£k a month", color=MUTED, fontsize=9)
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle("Monthly net sales, actual vs budget", x=0.01, ha="left", fontweight="bold", color=INK)
    fig.tight_layout()
    paths.append(out / "monthly.png")
    fig.savefig(paths[-1], dpi=160)
    plt.close(fig)
    return paths


def commentary(ds: Dataset, month: int) -> str:
    """The written commentary that goes on page one of the pack. Every number is computed."""
    act, bud, py, issues = A.prepare(ds, month)
    h = A.headline(act, bud, py)
    brands = A.summary(act, bud, py, ["brand"])
    terr = A.summary(act, bud, py, ["territory"])
    br = A.bridge(act, bud)
    tb = A.bridge(act, bud, ["territory"])
    mon = calendar.month_name[month]

    def money(v: float) -> str:
        return (
            f"{'+' if v >= 0 else '−'}£{abs(v) / 1e6:.2f}m"
            if abs(v) >= 1e6
            else f"{'+' if v >= 0 else '−'}£{abs(v) / 1e3:,.0f}k"
        )

    n, b = br.loc["Brand N"], br.loc["Brand B"]
    nt = A.summary(
        act[act["brand"] == "Brand N"], bud[bud["brand"] == "Brand N"], py[py["brand"] == "Brand N"], ["territory"]
    ).sort_values("pct_budget", ascending=False)
    leaders = " and ".join(TERRITORIES[c][0] for c in nt.index[:2])
    sco = act[(act["brand"] == "Brand I") & (act["territory"] == "SCO")]
    sco_b = bud[(bud["brand"] == "Brand I") & (bud["territory"] == "SCO")]
    h1 = sco[sco["month"] <= 6]["sales_gbp"].sum() / sco_b[sco_b["month"] <= 6]["sales_gbp"].sum()
    h2 = sco[sco["month"] > 6]["sales_gbp"].sum() / sco_b[sco_b["month"] > 6]["sales_gbp"].sum()
    sco_i = tb.loc[("SCO", "Brand I")]
    irl = tb.loc["IRL"].sum()
    worst = terr.sort_values("pct_budget").iloc[0]
    lines = [
        f"# Commentary: year to date {mon}",
        "",
        "_Fictional company and data. Generated by `commercial-pack commentary`._",
        "",
        f"**Net sales £{h['actual'] / 1e6:.1f}m, {h['pct_budget']:.1%} of budget ({money(h['vs_budget'])}) and "
        f"{h['growth_py']:+.1%} on last year.**",
        "",
        f"- **Brand N** is {money(brands.loc['Brand N', 'vs_budget'])} against budget "
        f"({brands.loc['Brand N', 'pct_budget']:.0%}), almost all volume ({money(n['volume'])}). "
        f"{leaders} are furthest ahead ({nt['pct_budget'].iloc[0]:.0%} and {nt['pct_budget'].iloc[1]:.0%} of budget).",
        f"- **Brand I** is {money(brands.loc['Brand I', 'vs_budget'])} ({brands.loc['Brand I', 'pct_budget']:.0%}). "
        f"Scotland accounts for {money(sco_i['volume'])} of volume, consistent with reimbursement arriving later "
        f"than budgeted. Scotland reached {h1:.0%} of budget in January to June and {h2:.0%} since.",
        f"- **Brand B** is {money(brands.loc['Brand B', 'vs_budget'])} ({brands.loc['Brand B', 'pct_budget']:.0%}) "
        f"even though volume is close to plan: patients are moving to the smaller pack, a mix effect of "
        f"{money(b['mix'])}.",
        f"- **Ireland**: the July list price cut cost {money(irl['price'])} in price, partly offset by "
        f"{money(irl['fx'])} from a stronger euro against the budget rate.",
        f"- **Territories**: {TERRITORIES[worst.name][0]} is the weakest at {worst['pct_budget']:.1%} of budget "
        f"({worst['rag']}). {(terr['rag'] == 'Green').sum()} of {len(terr)} territories are green.",
        "",
        "**Data notes:** " + "; ".join(f"{x.check.lower()}: {x.rows}, {x.action}" for x in issues if x.rows) + ".",
        "",
        f"_Volume {money(br['volume'].sum())}, mix {money(br['mix'].sum())}, price {money(br['price'].sum())}, "
        f"FX {money(br['fx'].sum())}._",
        "",
    ]
    return "\n".join(lines)
