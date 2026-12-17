from restaurant_menu_engineering_bi import charts, dashboard
from restaurant_menu_engineering_bi.cli import main


def test_charts_are_written(con, tmp_path):
    paths = charts.render_all(con, tmp_path)
    assert len(paths) == 4
    for p in paths:
        assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert p.stat().st_size > 20_000


def test_dashboard_is_standalone_html(con, tmp_path):
    out = dashboard.build_dashboard(con, tmp_path / "dash.html")
    html = out.read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    assert "plotly" in html.lower() and "Menu engineering table" in html
    assert html.count('class="tile"') == 6


def test_cli_end_to_end(raw_dir, tmp_path, capsys):
    db = tmp_path / "w.duckdb"
    assert main(["--db", str(db), "build", "--raw", str(raw_dir)]) == 0
    assert main(["--db", str(db), "kpis"]) == 0
    assert main(["--db", str(db), "matrix", "--category", "Mains"]) == 0
    assert main(["--db", str(db), "metric", "net_sales", "cm_pct", "--by", "channel"]) == 0
    assert main(["--db", str(db), "metric", "nope"]) == 2
    assert main(["--db", str(db), "channels"]) == 0
    assert main(["--db", str(db), "price-review"]) == 0
    assert main(["metrics"]) == 0
    out = capsys.readouterr().out
    assert "[PASS]" in out and "Stars" in out and "Delivery (aggregator)" in out
