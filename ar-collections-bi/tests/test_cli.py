"""End-to-end CLI tests on a small warehouse."""

from __future__ import annotations

import pytest

from ar_collections_bi.charts import CHARTS
from ar_collections_bi.cli import main


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    path = tmp_path_factory.mktemp("wh") / "ar.duckdb"
    assert main(["--db", str(path), "build", "--seed", "42"]) == 0
    return path


def test_build_reports_checks(db, capsys):
    assert main(["--db", str(db), "check"]) == 0
    assert "[FAIL]" not in capsys.readouterr().out


def test_kpis_whole_business_and_slice(db, capsys):
    assert main(["--db", str(db), "kpis"]) == 0
    assert main(["--db", str(db), "kpis", "--by", "segment=Housebuilder"]) == 0
    out = capsys.readouterr().out
    assert "DSO (3-month)" in out and "KPIs for Housebuilder" in out


def test_scorecard_and_worklist(db, capsys):
    assert main(["--db", str(db), "scorecard"]) == 0
    assert main(["--db", str(db), "worklist", "--top", "3"]) == 0
    out = capsys.readouterr().out
    assert "Tom Barker" in out and "next_action" in out


def test_outputs(db, tmp_path):
    assert main(["--db", str(db), "charts", "--out", str(tmp_path / "img")]) == 0
    for name in CHARTS:
        assert (tmp_path / "img" / name).stat().st_size > 10_000
    assert main(["--db", str(db), "dashboard", "--out", str(tmp_path / "dash")]) == 0
    assert (tmp_path / "dash" / "index.html").exists()
    assert main(["docs", "--out", str(tmp_path / "KPI.md")]) == 0
    assert "# KPI definitions" in (tmp_path / "KPI.md").read_text(encoding="utf-8")


def test_errors_return_exit_code_2(db, tmp_path, capsys):
    assert main(["--db", str(tmp_path / "none.duckdb"), "kpis"]) == 2
    assert main(["--db", str(db), "kpis", "--by", "region=Atlantis"]) == 2
    assert "error:" in capsys.readouterr().out
