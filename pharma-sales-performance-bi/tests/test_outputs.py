import json
import re

from openpyxl import load_workbook

from pharma_sales_bi.cli import main
from pharma_sales_bi.dashboard import dashboard_payload, render_dashboard
from pharma_sales_bi.excel_export import export_excel


def test_dashboard_payload(con):
    p = dashboard_payload(con)
    assert len(p["rows"]) == 1380
    assert p["period"]["latest"] == 202611
    assert len(p["regions"]) == 10


def test_dashboard_html_is_standalone(con, tmp_path):
    html = render_dashboard(con, tmp_path / "d.html").read_text(encoding="utf-8")
    assert "/*__DATA__*/" not in html and "<script src=" not in html
    data = json.loads(re.search(r"const D = (\{.*?\});\n", html, re.S).group(1))
    assert data["brand"] == "Bronquara"
    assert "fictional" in html


def test_excel_pack(con, tmp_path):
    wb = load_workbook(export_excel(con, tmp_path / "pack.xlsx"))
    assert wb.sheetnames == ["KPI summary", "Regions", "Accounts"]
    assert wb["KPI summary"]["A4"].value == "Net sales YTD"
    assert wb["Accounts"].max_row == 61


def test_cli_commands(tmp_path, capsys):
    assert main(["kpis"]) == 0
    assert "UK Jan-Nov 2026" in capsys.readouterr().out
    assert main(["findings"]) == 0
    assert main(["build", "--db", str(tmp_path / "w.duckdb")]) == 0
    assert main(["charts", "--out-dir", str(tmp_path / "img")]) == 0
    assert main(["all", "--out-dir", str(tmp_path / "out")]) == 0
    assert (tmp_path / "out" / "kpi_pack.xlsx").exists()
    assert len(list((tmp_path / "img").glob("*.png"))) == 3
