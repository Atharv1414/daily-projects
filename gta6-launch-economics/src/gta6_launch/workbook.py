"""The Excel model: every money calculation as a live formula, driven by a scenario switch.

Sheets: Summary, Inputs (assumptions, switch in C3), Facts (sourced numbers), Money (the $3.79bn split, implied
copies, guidance check), Streaming (who earned what from launch-week streams), Attention and Market (results of the
Python analyses, as values), Sources.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from gta6_launch import attention as A
from gta6_launch import market as K
from gta6_launch.assumptions import ASSUMPTIONS, CREATOR_SHARE
from gta6_launch.facts import FACTS
from gta6_launch.money import PLATFORMS

HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1C5CAB")
INPUT_FILL = PatternFill("solid", fgColor="FFF4CC")
BOLD = Font(bold=True)
MONEY = "#,##0.0;[Red]-#,##0.0"
PCT = "0.0%"


def _header(ws, row: int, values: list[str]) -> None:
    for i, val in enumerate(values, start=1):
        c = ws.cell(row=row, column=i, value=val)
        c.font, c.fill = HEAD, HEAD_FILL


def _widths(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def build(path: Path, scenario: int = 2) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    inputs = wb.create_sheet("Inputs")
    facts = wb.create_sheet("Facts")

    # ---------- Facts ----------
    _header(facts, 1, ["Key", "What", "Value", "Unit", "Grade", "Source", "Published", "Link"])
    fact_cell: dict[str, str] = {}
    for r, f in enumerate(FACTS.values(), start=2):
        facts.append([f.key, f.what, f.value, f.unit, f.grade, f.source, f.published, f.url])
        fact_cell[f.key] = f"Facts!$C${r}"
    _widths(facts, [24, 70, 10, 10, 7, 44, 12, 60])

    # ---------- Inputs ----------
    inputs["A1"] = "Assumptions (yellow cells can be changed)"
    inputs["A1"].font = Font(bold=True, size=13)
    inputs["A3"] = "Scenario: 1 Low, 2 Base, 3 High"
    inputs["A3"].font = BOLD
    inputs["C3"] = scenario
    inputs["C3"].fill = INPUT_FILL
    dv = DataValidation(type="whole", operator="between", formula1="1", formula2="3", showErrorMessage=True)
    inputs.add_data_validation(dv)
    dv.add("C3")
    _header(inputs, 5, ["Key", "Unit", "Low", "Base", "High", "In use", "Why"])
    inp: dict[str, str] = {}
    inp_col: dict[str, dict[str, str]] = {}
    for r, a in enumerate(ASSUMPTIONS.values(), start=6):
        inputs.append([a.key, a.unit, a.low, a.base, a.high, f"=CHOOSE($C$3,C{r},D{r},E{r})", a.why])
        for col in "CDE":
            inputs[f"{col}{r}"].fill = INPUT_FILL
        inputs[f"G{r}"].alignment = Alignment(wrap_text=True, vertical="top")
        inp[a.key] = f"Inputs!$F${r}"
        inp_col[a.key] = {"low": f"Inputs!$C${r}", "high": f"Inputs!$E${r}"}
    share_row = len(ASSUMPTIONS) + 8
    inputs.cell(row=share_row - 1, column=1, value="Creator share of platform money (platform terms)").font = BOLD
    for i, p in enumerate(PLATFORMS):
        r = share_row + i
        inputs.cell(row=r, column=1, value=f"creator_share_{p}")
        inputs.cell(row=r, column=6, value=CREATOR_SHARE[p]).fill = INPUT_FILL
        inp[f"creator_share_{p}"] = f"Inputs!$F${r}"
    _widths(inputs, [24, 22, 9, 9, 9, 9, 110])

    # ---------- Money ----------
    m = wb.create_sheet("Money")
    m["A1"] = "Where the $3.79bn of day-one retail sales went ($m)"
    m["A1"].font = Font(bold=True, size=13)
    rows = [
        ("Day-one retail sales", f"={fact_cell['day1_retail']}"),
        ("Sales tax / VAT", f"=B3*{inp['tax_share']}"),
        ("Sales before tax", "=B3-B4"),
        ("  bought from digital stores", f"=B5*{inp['digital_share']}"),
        ("  bought boxed (download code in box)", "=B5-B6"),
        ("Sony & Microsoft store fees", f"=B6*{inp['platform_fee']}"),
        ("Retailers & console royalties (boxed)", f"=B7*(1-{inp['physical_keep']})"),
        ("Take-Two (Rockstar)", "=B5-B8-B9"),
        ("Check: parts add up to retail (should be 0)", "=B3-(B4+B8+B9+B10)"),
        (None, None),
        (
            "Average price paid before tax ($)",
            f"=((1-{inp['ultimate_share']})*{fact_cell['price_standard']}"
            f"+{inp['ultimate_share']}*{fact_cell['price_ultimate']})"
            f"*{inp['price_index']}",
        ),
        ("Copies implied (m)", "=B5/B13"),
        ("Copies sold before release (m)", f"={fact_cell['prerelease_units']}"),
        ("Copies bought on launch day itself (m)", "=B14-B15"),
        ("Take-Two income per copy ($)", "=B10/B14"),
        (None, None),
        ("Take-Two outlook check (Oct-Dec 2026 quarter)", None),
        ("Net Bookings outlook, low", f"={fact_cell['q3_guide_low']}"),
        ("Net Bookings outlook, high", f"={fact_cell['q3_guide_high']}"),
        ("Rest of Take-Two without GTA VI, high", f"={inp_col['baseline_ex_gta6']['low']}"),
        ("Rest of Take-Two without GTA VI, low", f"={inp_col['baseline_ex_gta6']['high']}"),
        ("GTA VI implied by the outlook, low", "=B20-B22"),
        ("GTA VI implied by the outlook, high", "=B21-B23"),
        ("Day one as a share of the implied quarter, low", "=B10/B25"),
        ("Day one as a share of the implied quarter, high", "=B10/B24"),
    ]
    for i, (label, formula) in enumerate(rows, start=3):
        if label is None:
            continue
        m.cell(row=i, column=1, value=label)
        if formula is not None:
            c = m.cell(row=i, column=2, value=formula)
            c.number_format = PCT if "share of the implied" in label else MONEY
    for r in (10, 26, 27):
        m.cell(row=r, column=1).font = BOLD
    m["A19"].font = BOLD
    _widths(m, [52, 14])

    # ---------- Streaming ----------
    s = wb.create_sheet("Streaming")
    s["A1"] = "Launch-week streaming: who earned what ($m)"
    s["A1"].font = Font(bold=True, size=13)
    _header(
        s,
        3,
        ["Platform", "Share of hours", "Hours watched (m)", "$ per hour to creators", "Creators ($m)", "Platform ($m)"],
    )
    share_sum = "+".join(fact_cell[f"prelaunch_{p}_share"] for p in PLATFORMS)
    for i, p in enumerate(PLATFORMS):
        r = 4 + i
        s.cell(row=r, column=1, value=p.title() if p != "youtube" else "YouTube")
        s.cell(row=r, column=2, value=f"={fact_cell[f'prelaunch_{p}_share']}/({share_sum})").number_format = PCT
        s.cell(row=r, column=3, value=f"={fact_cell['hours_week1']}*B{r}").number_format = MONEY
        s.cell(row=r, column=4, value=f"={inp[f'rate_{p}']}").number_format = "0.000"
        s.cell(row=r, column=5, value=f"=C{r}*D{r}").number_format = "#,##0.00"
        s.cell(
            row=r, column=6, value=f"=E{r}*(1-{inp[f'creator_share_{p}']})/{inp[f'creator_share_{p}']}"
        ).number_format = "#,##0.00"
    s["A7"] = "Total"
    s["A7"].font = BOLD
    for col in "BCEF":
        s[f"{col}7"] = f"=SUM({col}4:{col}6)"
        s[f"{col}7"].font = BOLD
    s["B7"].number_format = PCT
    extra = [
        (
            "TheBurntPeanut, launch week ($m)",
            f"={fact_cell['top_streamer_hours']}*({inp['youtube_share_top']}*{inp['rate_youtube']}"
            f"+(1-{inp['youtube_share_top']})*{inp['rate_twitch']})",
        ),
        (
            "IShowSpeed, first 24 hours ($m)",
            f"={fact_cell['speed_day1_hours']}*({inp['rate_youtube']}+{inp['rate_twitch']})/2",
        ),
        (
            "Advertising value of the coverage to Take-Two ($m)",
            f"={fact_cell['hours_week1']}*{inp['ads_per_hour']}*{inp['cpm']}/1000",
        ),
        ("Creators' income per $1 Take-Two made on day one ($)", "=E7/Money!B10"),
    ]
    for i, (label, formula) in enumerate(extra, start=9):
        s.cell(row=i, column=1, value=label)
        s.cell(row=i, column=5, value=formula).number_format = "0.000" if "per $1" in label else "#,##0.00"
    _widths(s, [52, 15, 18, 22, 14, 14])

    # ---------- Attention and Market (values from the Python analyses) ----------
    att = wb.create_sheet("Attention")
    sp = A.spikes(A.load("wiki_en_articles"))
    _header(
        att,
        1,
        [
            "English Wikipedia article",
            "October daily average",
            "Peak",
            "Peak date",
            "Peak / October",
            "Extra views 17-30 Nov",
            "Half-life (days)",
        ],
    )
    for name, row in sp.iterrows():
        att.append(
            [
                name.replace("_", " "),
                round(row.baseline),
                int(row.peak),
                row.peak_date.date(),
                round(row.multiple, 1),
                round(row.excess),
                round(row.half_life_days, 1),
            ]
        )
    att.append([])
    start = att.max_row + 1
    _header(
        att,
        start,
        [
            "Launch (English Wikipedia)",
            "Release",
            "Quiet baseline",
            "Peak",
            "Peak / baseline",
            "Launch-week views",
            "Day 11 / peak",
        ],
    )
    for _, b in A.benchmarks().iterrows():
        att.append(
            [
                b.game,
                b.launch,
                round(b.baseline),
                int(b.peak),
                round(b.multiple, 1),
                int(b.launch_week_views),
                round(b.day11_vs_peak, 3),
            ]
        )
    att.append([])
    start = att.max_row + 1
    _header(att, start, ["Language", "October daily average", "Peak", "Peak / October", "Share of launch-day views"])
    for code, row in A.language_table(A.load("wiki_gta6_languages")).iterrows():
        att.append(
            [code, round(row.baseline), int(row.peak), round(row.multiple, 1), round(row.share_of_launch_day, 4)]
        )
    _widths(att, [30, 20, 12, 14, 16, 22, 16])

    mk = wb.create_sheet("Market")
    model, table, _ = K.study()
    mk["A1"] = (
        f"Market model fitted {model.start.date()} to {model.end.date()}: alpha {model.alpha:.5f}, "
        f"beta {model.beta:.3f}, R-squared {model.r2:.3f}"
    )
    _header(
        mk,
        3,
        [
            "Event",
            "Window",
            "From",
            "To",
            "TTWO return",
            "Nasdaq-100 return",
            "Abnormal (market model)",
            "t",
            "Abnormal (market-adjusted)",
            "t",
        ],
    )
    for _, r in table.iterrows():
        mk.append(
            [
                r.event,
                r.window,
                r["from"],
                r.to,
                r.ttwo_return,
                r.market_return,
                r.car,
                round(r.t, 2),
                r.car_market_adjusted,
                round(r.t_market_adjusted, 2),
            ]
        )
    for row in mk.iter_rows(min_row=4, min_col=5, max_col=9):
        for c in row:
            if c.column != 8:
                c.number_format = PCT
    _widths(mk, [62, 10, 12, 12, 13, 17, 24, 7, 26, 7])

    # ---------- Summary ----------
    summary["A1"] = "GTA VI launch economics: who earned what"
    summary["A1"].font = Font(bold=True, size=14)
    summary["A2"] = '="Scenario in use: "&CHOOSE(Inputs!C3,"Low","Base","High")&" (change it on Inputs!C3)"'
    lines = [
        ("Day-one retail sales ($m)", "=Money!B3"),
        ("Take-Two's share ($m)", "=Money!B10"),
        ("Sony & Microsoft store fees ($m)", "=Money!B8"),
        ("Copies implied (m)", "=Money!B14"),
        ("Day one vs GTA VI's whole quarter in Take-Two's outlook (low)", "=Money!B26"),
        ("Day one vs GTA VI's whole quarter in Take-Two's outlook (high)", "=Money!B27"),
        ("Streamers' launch-week income ($m)", "=Streaming!E7"),
        ("Streaming platforms' share ($m)", "=Streaming!F7"),
        ("Advertising value of the coverage ($m)", "=Streaming!E11"),
    ]
    for i, (label, formula) in enumerate(lines, start=4):
        summary.cell(row=i, column=1, value=label)
        c = summary.cell(row=i, column=2, value=formula)
        c.number_format = PCT if "outlook" in label else MONEY
    _widths(summary, [62, 14])

    src = wb.create_sheet("Sources")
    _header(src, 1, ["Source", "Link"])
    seen = []
    for f in FACTS.values():
        if f.url not in seen:
            seen.append(f.url)
            src.append([f.source, f.url])
    src.append(["Wikimedia pageviews API (user agent, daily)", "https://wikimedia.org/api/rest_v1/"])
    src.append(["Yahoo Finance chart API (daily adjusted close)", "https://query1.finance.yahoo.com/v8/finance/chart/"])
    _widths(src, [60, 110])

    wb.save(path)
    return path


def frame(sheet: str, path: Path) -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=sheet, header=None)
