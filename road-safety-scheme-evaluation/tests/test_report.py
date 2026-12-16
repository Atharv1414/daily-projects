import json

import pandas as pd
import pytest

from road_safety_scheme_evaluation.cli import main
from road_safety_scheme_evaluation.report import NEXT_SITES, findings, pct

CHARTS = {"headline", "placebo_years", "scheme_types", "value", "severity", "what_next"}


def options(folder):
    return ["--data", f"{folder}/raw", "--reports", f"{folder}/reports", "--docs", f"{folder}/docs"]


def test_the_command_line_runs_from_nothing_to_a_report(tmp_path, capsys):
    where = options(tmp_path)
    assert main([*where, "generate", "--sites", "900", "--seed", "5"]) == 0
    assert main([*where, "report"]) == 0
    assert "empirical_bayes" in capsys.readouterr().out
    assert {p.stem for p in (tmp_path / "docs").glob("*.png")} == CHARTS
    text = (tmp_path / "reports/findings.md").read_text()
    assert "nan" not in text.lower()
    following = pd.read_csv(tmp_path / "reports/next_sites.csv")
    assert len(following) == NEXT_SITES
    assert following["excess"].is_monotonic_decreasing
    assert json.loads((tmp_path / "reports/summary.json").read_text())["alpha"] > 0


def test_the_validate_command_writes_its_table_and_chart(tmp_path, capsys):
    assert main([*options(tmp_path), "validate", "--worlds", "2"]) == 0
    assert (tmp_path / "docs/validation.png").exists()
    assert len(pd.read_csv(tmp_path / "reports/validation.csv")) == 4


def test_a_report_without_data_fails_with_advice(tmp_path, caplog):
    assert main([*options(tmp_path), "report"]) == 1
    assert "road-safety generate" in caplog.text


def test_the_same_seed_makes_the_same_files(tmp_path):
    for name in ("one", "two"):
        main([*options(tmp_path / name), "generate", "--sites", "300"])
    for file in ("collisions.csv", "traffic.csv", "schemes.csv"):
        one, two = ((tmp_path / n / "raw" / file).read_bytes() for n in ("one", "two"))
        assert one == two


def test_the_text_agrees_with_the_tables(analysis):
    text = findings(analysis)
    bayes = analysis.effect("empirical_bayes")
    assert f"**{pct(bayes['ratio'])}**" in text
    for scheme in analysis.data.schemes["scheme"].unique():
        assert f"| {scheme} |" in text


@pytest.mark.parametrize(("ratio", "words"), [(0.85, "15% fewer"), (1.1, "10% more")])
def test_change_in_words(ratio, words):
    assert pct(ratio) == words
