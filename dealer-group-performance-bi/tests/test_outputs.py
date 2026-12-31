import json
import re

import duckdb

from dealer_group_performance_bi import charts, dashboard
from dealer_group_performance_bi.cli import main


def test_charts_are_written(con, tmp_path):
    paths = charts.render_all(con, tmp_path)
    assert len(paths) == 4
    assert all(p.stat().st_size > 5_000 for p in paths)


def test_dashboard_embeds_data_for_every_site(con, tmp_path):
    path = dashboard.build_dashboard(con, tmp_path / "d.html", embed_plotly=False)
    html = path.read_text(encoding="utf-8")
    payload = json.loads(re.search(r"const D = (\{.*?\});\n", html, re.S).group(1))
    assert payload["sites"] == ["Halifax", "Harrogate", "Leeds", "Wakefield", "York"]
    assert set(payload["techs"]) == set(payload["sites"])
    assert "__DATA__" not in html and "fictional data" in html


def test_cli_report(capsys):
    assert main(["report"]) == 0
    out = capsys.readouterr().out
    assert "Group" in out and "Harrogate" in out


def test_cli_all_writes_outputs(tmp_path, capsys):
    assert main(["all", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "dashboard.html").exists()
    assert len(list((tmp_path / "charts").glob("*.png"))) == 4


def test_cli_rebuilds_an_existing_db_file(tmp_path, capsys):
    db = tmp_path / "dealer.duckdb"
    assert main(["build", "--db", str(db)]) == 0
    with duckdb.connect(str(db)) as con:
        con.execute("CREATE TABLE my_notes AS SELECT 1 AS id")
    assert main(["build", "--db", str(db), "--seed", "7"]) == 0
    with duckdb.connect(str(db)) as con:
        assert con.execute("SELECT count(*) FROM dim_site").fetchone()[0] == 5
        assert con.execute("SELECT count(*) FROM my_notes").fetchone()[0] == 1
