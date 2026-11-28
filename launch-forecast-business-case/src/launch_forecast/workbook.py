"""The forecast as an Excel model with live formulas and a scenario switch (Inputs!C3: 1 Low, 2 Base, 3 High).

Every forecast number is a formula, so a reviewer can change an assumption and watch it flow through.
tests/test_model.py recalculates this workbook for all three scenarios and checks it against model.py.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from launch_forecast import model as M

HEAD = PatternFill("solid", fgColor="23304A")
HFONT = Font(color="FFFFFF", bold=True)
INPUT = PatternFill("solid", fgColor="FFF4CC")  # yellow = an assumption you can change
BOLD = Font(bold=True)
TOP = Border(top=Side(style="thin", color="23304A"))
GBP, PCT, NUM = "£#,##0;[Red]-£#,##0", "0.0%", "#,##0"

# (key, label, low, base, high, format). Low/high only differ where the scenario changes the input.
LOW, BASE, HIGH = M.SCENARIOS["Low"], M.SCENARIOS["Base"], M.SCENARIOS["High"]
INPUTS = [
    ("focal", "Focal epilepsy share", BASE.focal_share, BASE.focal_share, BASE.focal_share, PCT),
    ("treated", "Treated with anti-seizure medicines", BASE.treated_share, BASE.treated_share, BASE.treated_share, PCT),
    (
        "dr",
        "Drug-resistant share",
        BASE.drug_resistant_share,
        BASE.drug_resistant_share,
        BASE.drug_resistant_share,
        PCT,
    ),
    (
        "eligible",
        "Eligible for an add-on (not on surgery pathway)",
        BASE.eligible_share,
        BASE.eligible_share,
        BASE.eligible_share,
        PCT,
    ),
    ("peak", "Peak share of addressable patients", LOW.peak_share, BASE.peak_share, HIGH.peak_share, PCT),
    ("ytp", "Years from access to peak", LOW.years_to_peak, BASE.years_to_peak, HIGH.years_to_peak, "0.0"),
    ("persist", "Persistence (paid share of a treated year)", LOW.persistence, BASE.persistence, HIGH.persistence, PCT),
    ("delay", "Reimbursement delay vs plan (months)", 6, 0, -3, "0"),
    (
        "gbp",
        "Annual cost of treatment, UK (£)",
        LOW.annual_cost_gbp,
        BASE.annual_cost_gbp,
        HIGH.annual_cost_gbp,
        "£#,##0",
    ),
    (
        "eur",
        "Annual cost of treatment, Ireland (€)",
        LOW.annual_cost_eur,
        BASE.annual_cost_eur,
        HIGH.annual_cost_eur,
        "€#,##0",
    ),
    ("fx", "£ per €", BASE.gbp_per_eur, BASE.gbp_per_eur, BASE.gbp_per_eur, "0.000"),
    ("loe", "Loss of exclusivity (year)", BASE.loe_year, BASE.loe_year, BASE.loe_year, "0"),
    (
        "loedrop",
        "Price fall at loss of exclusivity",
        BASE.loe_price_drop,
        BASE.loe_price_drop,
        BASE.loe_price_drop,
        PCT,
    ),
    ("cogs", "Cost of goods (% of revenue)", BASE.cogs_share, BASE.cogs_share, BASE.cogs_share, PCT),
    ("l1", "Launch marketing, year 1 (£)", *(BASE.launch_costs[0],) * 3, GBP),
    ("l2", "Launch marketing, year 2 (£)", *(BASE.launch_costs[1],) * 3, GBP),
    ("l3", "Launch marketing, year 3 (£)", *(BASE.launch_costs[2],) * 3, GBP),
    ("ff", "Field force allocation a year (£)", BASE.field_force, BASE.field_force, BASE.field_force, GBP),
    ("med", "Medical affairs a year (£)", BASE.medical_affairs, BASE.medical_affairs, BASE.medical_affairs, GBP),
    ("mkt", "Ongoing marketing (% of revenue)", BASE.marketing_share, BASE.marketing_share, BASE.marketing_share, PCT),
    (
        "pre",
        "Pre-launch investment, 2026 (£)",
        BASE.pre_launch_investment,
        BASE.pre_launch_investment,
        BASE.pre_launch_investment,
        GBP,
    ),
    ("rate", "Discount rate", BASE.discount_rate, BASE.discount_rate, BASE.discount_rate, PCT),
]
FIRST = 6  # first input row


def ref(key: str) -> str:
    """Absolute reference to the selected value of an input."""
    row = FIRST + [k for k, *_ in INPUTS].index(key)
    return f"Inputs!$F${row}"


def _head(ws, row: int, labels: list[str], start: int = 1) -> None:
    for j, lab in enumerate(labels, start=start):
        c = ws.cell(row=row, column=j, value=lab)
        c.fill, c.font = HEAD, HFONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def build(path: Path, scenario: int = 2) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = "HX-201 launch forecast: assumptions"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A3"], ws["C3"] = "Scenario (1 Low, 2 Base, 3 High)", scenario
    ws["A3"].font = BOLD
    ws["C3"].fill, ws["C3"].font = INPUT, BOLD
    ws["D3"] = '=CHOOSE(C3,"Low","Base","High")'
    dv = DataValidation(type="whole", operator="between", formula1="1", formula2="3")
    ws.add_data_validation(dv)
    dv.add("C3")
    _head(ws, 5, ["Assumption", "Low", "Base", "High", "Source / note", "Selected"])
    notes = {
        "focal": "About 6 in 10 adults with epilepsy have focal seizures (planning assumption)",
        "dr": "About 1 in 3 do not become seizure-free on medicines (Kwan & Brodie, NEJM 2000)",
        "peak": "Analog: newer add-on options reach low single-digit to high single-digit shares",
        "delay": "Shifts every market's access date; plan = NICE +6m, SMC/AWMSG/NI +9m, HSE +18m",
        "loedrop": "Lacosamide's NHS cost per item fell 70% after generics (see the market insights project)",
        "rate": "Company hurdle rate (assumption)",
    }
    for i, (key, label, lo, base, hi, fmt) in enumerate(INPUTS, start=FIRST):
        ws.cell(row=i, column=1, value=label)
        for j, v in ((2, lo), (3, base), (4, hi)):
            c = ws.cell(row=i, column=j, value=v)
            c.number_format, c.fill = fmt, INPUT
        ws.cell(row=i, column=5, value=notes.get(key, ""))
        c = ws.cell(row=i, column=6, value=f"=CHOOSE($C$3,B{i},C{i},D{i})")
        c.number_format, c.font = fmt, BOLD
    ws.column_dimensions["A"].width = 46
    for L in "BCD":
        ws.column_dimensions[L].width = 12
    ws.column_dimensions["E"].width = 70
    ws.column_dimensions["F"].width = 14
    ws.freeze_panes = "B6"

    # Markets: funnel and access timing.
    mk = wb.create_sheet("Markets")
    mk["A1"] = "Markets: patients and access timing"
    mk["A1"].font = Font(bold=True, size=14)
    _head(
        mk,
        3,
        [
            "Market",
            "People with epilepsy",
            "Planned access (months after launch)",
            "Currency",
            "Access month (scenario)",
            "Addressable patients",
            "Annual cost per patient (£)",
        ],
    )
    for i, (name, m) in enumerate(BASE.markets.items(), start=4):
        mk.cell(row=i, column=1, value=name)
        mk.cell(row=i, column=2, value=m.people_with_epilepsy).number_format = NUM
        mk.cell(row=i, column=3, value=m.access_month)
        mk.cell(row=i, column=4, value=m.currency)
        for j in (2, 3):
            mk.cell(row=i, column=j).fill = INPUT
        mk.cell(row=i, column=5, value=f"=MAX(0,C{i}+{ref('delay')})")
        mk.cell(
            row=i, column=6, value=f"=B{i}*{ref('focal')}*{ref('treated')}*{ref('dr')}*{ref('eligible')}"
        ).number_format = NUM
        mk.cell(row=i, column=7, value=f'=IF(D{i}="EUR",{ref("eur")}*{ref("fx")},{ref("gbp")})').number_format = GBP
    last_m = 3 + len(BASE.markets)
    t = last_m + 1
    mk.cell(row=t, column=1, value="Total").font = BOLD
    for j in (2, 6):
        L = get_column_letter(j)
        c = mk.cell(row=t, column=j, value=f"=SUM({L}4:{L}{last_m})")
        c.number_format, c.font, c.border = NUM, BOLD, TOP
    for j, w in zip("ABCDEFG", (20, 16, 18, 10, 16, 16, 18), strict=True):
        mk.column_dimensions[j].width = w

    # Forecast: patients and revenue by market and year.
    fc = wb.create_sheet("Forecast")
    fc["A1"] = "Patients on treatment and revenue"
    fc["A1"].font = Font(bold=True, size=14)
    fc["A3"] = "Year index"
    fc["A4"] = "Year"
    for k, year in enumerate(M.YEARS):
        col = get_column_letter(k + 2)
        fc[f"{col}3"] = k
        fc[f"{col}4"] = year
        fc[f"{col}4"].font = BOLD
    fc["A6"] = "Patients on treatment (average in year)"
    fc["A6"].font = BOLD
    p_first = 7
    for r, name in enumerate(BASE.markets, start=p_first):
        mrow = 4 + list(BASE.markets).index(name)
        fc.cell(row=r, column=1, value=name)
        for k in range(len(M.YEARS)):
            col = get_column_letter(k + 2)
            xs = f"MIN(1,MAX(0,({col}$3*12-Markets!$E${mrow})/12)/{ref('ytp')})"
            xe = f"MIN(1,MAX(0,({col}$3*12+12-Markets!$E${mrow})/12)/{ref('ytp')})"
            fc[f"{col}{r}"] = f"=Markets!$F${mrow}*{ref('peak')}*({xs}^2*(3-2*{xs})+{xe}^2*(3-2*{xe}))/2"
            fc[f"{col}{r}"].number_format = NUM
    p_last = p_first + len(BASE.markets) - 1
    fc.cell(row=p_last + 1, column=1, value="Total patients").font = BOLD
    for k in range(len(M.YEARS)):
        col = get_column_letter(k + 2)
        c = fc[f"{col}{p_last + 1}"]
        c.value, c.number_format, c.font, c.border = f"=SUM({col}{p_first}:{col}{p_last})", NUM, BOLD, TOP
    r_title = p_last + 3
    fc.cell(row=r_title, column=1, value="Revenue (£)").font = BOLD
    r_first = r_title + 1
    for r, name in enumerate(BASE.markets, start=r_first):
        mrow = 4 + list(BASE.markets).index(name)
        prow = p_first + list(BASE.markets).index(name)
        fc.cell(row=r, column=1, value=name)
        for k in range(len(M.YEARS)):
            col = get_column_letter(k + 2)
            fc[f"{col}{r}"] = (
                f"={col}{prow}*Markets!$G${mrow}*IF({col}$4>={ref('loe')},1-{ref('loedrop')},1)*{ref('persist')}"
            )
            fc[f"{col}{r}"].number_format = GBP
    r_last = r_first + len(BASE.markets) - 1
    rev_row = r_last + 1
    fc.cell(row=rev_row, column=1, value="Total revenue").font = BOLD
    for k in range(len(M.YEARS)):
        col = get_column_letter(k + 2)
        c = fc[f"{col}{rev_row}"]
        c.value, c.number_format, c.font, c.border = f"=SUM({col}{r_first}:{col}{r_last})", GBP, BOLD, TOP
    fc.column_dimensions["A"].width = 34
    for k in range(len(M.YEARS)):
        fc.column_dimensions[get_column_letter(k + 2)].width = 13

    # P&L and returns.
    pl = wb.create_sheet("P&L")
    pl["A1"] = "Profit and loss, cash flow and returns (£)"
    pl["A1"].font = Font(bold=True, size=14)
    pl["A3"] = "Year"
    for k, year in enumerate(M.YEARS):
        col = get_column_letter(k + 2)
        pl[f"{col}3"] = year
        pl[f"{col}3"].font = BOLD
        pl[f"{col}2"] = k
    lines = [
        ("Revenue", lambda c, k: f"=Forecast!{c}{rev_row}"),
        ("Cost of goods", lambda c, k: f"=-{c}4*{ref('cogs')}"),
        ("Launch marketing", lambda c, k: f"=-IF({c}2=0,{ref('l1')},IF({c}2=1,{ref('l2')},IF({c}2=2,{ref('l3')},0)))"),
        ("Ongoing marketing", lambda c, k: f"=-{c}4*{ref('mkt')}"),
        ("Field force", lambda c, k: f"=-IF({c}3<{ref('loe')},{ref('ff')},0)"),
        ("Medical affairs", lambda c, k: f"=-{ref('med')}"),
    ]
    for r, (label, f) in enumerate(lines, start=4):
        pl.cell(row=r, column=1, value=label)
        for k in range(len(M.YEARS)):
            col = get_column_letter(k + 2)
            pl[f"{col}{r}"] = f(col, k)
            pl[f"{col}{r}"].number_format = GBP
    net = 4 + len(lines)
    pl.cell(row=net, column=1, value="Net cash flow").font = BOLD
    cum = net + 1
    pl.cell(row=cum, column=1, value="Cumulative (after 2026 investment)")
    flag = cum + 1
    pl.cell(row=flag, column=1, value="Payback flag")
    for k in range(len(M.YEARS)):
        col = get_column_letter(k + 2)
        c = pl[f"{col}{net}"]
        c.value, c.number_format, c.font, c.border = f"=SUM({col}4:{col}{net - 1})", GBP, BOLD, TOP
        prev = f"{get_column_letter(k + 1)}{cum}" if k else f"-{ref('pre')}"
        pl[f"{col}{cum}"] = f"={prev}+{col}{net}" if k else f"=-{ref('pre')}+{col}{net}"
        pl[f"{col}{cum}"].number_format = GBP
        before = f"{get_column_letter(k + 1)}{cum}" if k else f"-{ref('pre')}"
        pl[f"{col}{flag}"] = f'=IF(AND({col}{cum}>=0,{before}<0),{col}3,"")'
    last_col = get_column_letter(len(M.YEARS) + 1)
    res = flag + 2
    assert f"B{res}" == RESULT_CELLS["scenario"], "update RESULT_CELLS if the P&L layout changes"
    results = [
        ("Scenario", "=Inputs!D3", None),
        ("NPV at the discount rate", f"=-{ref('pre')}+NPV({ref('rate')},B{net}:{last_col}{net})", GBP),
        ("Peak revenue", f"=MAX(B4:{last_col}4)", GBP),
        ("Peak patients", f"=MAX(Forecast!B{p_last + 1}:{last_col}{p_last + 1})", NUM),
        (
            "Payback year",
            f'=IF(COUNT(B{flag}:{last_col}{flag})=0,"Not within 10 years",MIN(B{flag}:{last_col}{flag}))',
            "0",
        ),
        ("Ten-year revenue", f"=SUM(B4:{last_col}4)", GBP),
    ]
    for i, (label, formula, fmt) in enumerate(results, start=res):
        pl.cell(row=i, column=1, value=label).font = BOLD
        c = pl.cell(row=i, column=2, value=formula)
        c.font = BOLD
        if fmt:
            c.number_format = fmt
    pl.column_dimensions["A"].width = 36
    for k in range(len(M.YEARS)):
        pl.column_dimensions[get_column_letter(k + 2)].width = 13
    pl.freeze_panes = "B4"

    wb.move_sheet("P&L", offset=-2)  # Inputs, then results, then the workings
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# Where build() puts the results on the P&L sheet (rows follow from the six P&L lines above them).
RESULT_CELLS = {"scenario": "B14", "npv": "B15", "peak_revenue": "B16", "peak_patients": "B17", "payback": "B18"}
