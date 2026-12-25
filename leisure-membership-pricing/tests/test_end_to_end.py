from dataclasses import replace
from pathlib import Path

from leisure_membership_pricing import __version__, charts, report
from leisure_membership_pricing.cli import main
from leisure_membership_pricing.pipeline import run

PROJECT = Path(__file__).resolve().parents[1]


def test_version():
    assert __version__ == "1.0.0"


def test_report_carries_the_model_numbers(results):
    text = report.build(results)
    assert "does not recommend one" in text and "Adopt option" not in text
    assert report.money(results.focus.extra_income) in text
    assert f"{results.log.rows_in:,}" in text
    assert "invented" in text
    for a in results.appraisals:
        assert a.projection.option.name in text


def test_report_recommends_when_an_option_passes(results):
    e = replace(results.focus, peak_ok=True)
    r = replace(results, recommended=e, focus=e, appraisals=[*results.appraisals[:-1], e])
    text = report.build(r)
    assert "Adopt option E" in text and "the only option that meets" in text
    assert report.summary_lines(r)[-1].startswith("Recommended: E.")


def test_committed_documents_match_the_model():
    r = run()
    assert (PROJECT / "docs" / "RECOMMENDATIONS.md").read_text(encoding="utf-8") == report.build(r)
    assert "\n".join(report.summary_lines(r)) in (PROJECT / "README.md").read_text(encoding="utf-8")


def test_summary_lists_every_option(results):
    lines = report.summary_lines(results)
    for o in "ABCDE":
        assert any(line.startswith(f"{o}. ") for line in lines)
    assert lines[-1].startswith("No option meets every criterion")


def test_money_format():
    assert report.money(165_301) == "£165k"
    assert report.money(-2_400_000) == "-£2.40m"


def test_charts_are_written(results, tmp_path):
    paths = charts.build(results, tmp_path)
    assert len(paths) == 5
    assert all(p.stat().st_size > 10_000 for p in paths)


def test_cli_sample(tmp_path, capsys):
    assert main(["sample", "--out", str(tmp_path), "--rows", "50"]) == 0
    assert (tmp_path / "membership_spells.csv").read_text().count("\n") == 51
    assert (tmp_path / "price_list.csv").exists() and (tmp_path / "turnstile_swipes.csv").exists()
    assert "sample" in capsys.readouterr().out


def test_cli_build_and_summary(tmp_path, capsys):
    assert main(["summary"]) == 0
    assert "No option meets every criterion" in capsys.readouterr().out
    assert main(["build", "--docs", str(tmp_path)]) == 0
    assert (tmp_path / "RECOMMENDATIONS.md").exists()
    assert len(list((tmp_path / "charts").glob("*.png"))) == 5
