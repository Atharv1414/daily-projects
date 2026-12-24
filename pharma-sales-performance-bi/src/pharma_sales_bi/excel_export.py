"""Excel KPI pack (openpyxl): a KPI summary sheet plus region and account scorecards."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from pharma_sales_bi.data_generator import BRAND
from pharma_sales_bi.metrics import account_scorecard, findings, national_kpis, region_scorecard

HEADER_FILL = PatternFill("solid", fgColor="1B64BE")
HEADER_FONT = Font(bold=True, color="FFFFFF")
PCT_COLUMNS = {"net_sales_growth", "target_attainment", "market_share", "penetration", "share_change_pts"}
GBP_COLUMNS = {"net_sales_ytd", "net_sales_pytd", "target_net_sales_ytd"}


def _write_frame(ws: Worksheet, df: pd.DataFrame) -> None:
    ws.append([c.replace("_", " ").capitalize() for c in df.columns])
    for cell in ws[1]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for row in df.itertuples(index=False):
        ws.append([None if pd.isna(v) else (v.item() if hasattr(v, "item") else v) for v in row])
    for idx, col in enumerate(df.columns, start=1):
        letter = get_column_letter(idx)
        fmt = "0.0%" if col in PCT_COLUMNS else "£#,##0" if col in GBP_COLUMNS else None
        if fmt:
            for cell in ws[letter][1:]:
                cell.number_format = fmt
        width = max(len(str(col)), *(len(str(v)) for v in df[col].head(50))) + 2
        ws.column_dimensions[letter].width = min(width, 40)
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions


def export_excel(con: duckdb.DuckDBPyConnection, out: str | Path) -> Path:
    """Write the workbook and return its path."""
    k = national_kpis(con)
    wb = Workbook()
    ws = wb.active
    ws.title = "KPI summary"
    ws["A1"] = f"{BRAND} commercial performance, {k.period_label} (synthetic data)"
    ws["A1"].font = Font(bold=True, size=14)
    rows = [
        ("Net sales YTD", k.net_sales_ytd, "£#,##0"),
        ("Growth vs same period last year", k.net_sales_growth, "0.0%"),
        ("Target attainment", k.target_attainment, "0.0%"),
        ("Market share (units)", k.market_share, "0.0%"),
        ("Penetration (active / eligible patients)", k.penetration, "0.0%"),
        ("New patient starts YTD", k.new_starts, "#,##0"),
        ("Patient stops YTD", k.stops, "#,##0"),
        ("Calls per eligible patient YTD", k.calls_per_eligible_patient, "0.00"),
    ]
    ws.append([])
    ws.append(["KPI", "Value"])
    for cell in ws[3]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
    for label, value, fmt in rows:
        ws.append([label, value])
        ws.cell(ws.max_row, 2).number_format = fmt
    ws.append([])
    ws.append(["Findings"])
    ws.cell(ws.max_row, 1).font = Font(bold=True)
    for f in findings(con):
        ws.append([f])
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 16
    _write_frame(wb.create_sheet("Regions"), region_scorecard(con))
    _write_frame(wb.create_sheet("Accounts"), account_scorecard(con))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
