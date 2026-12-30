import re

import pandas as pd
import pytest

from tenant_satisfaction_survey.cli import main
from tenant_satisfaction_survey.study import run, summarise
from tenant_satisfaction_survey.world import Settings, build


def test_the_same_seed_gives_the_same_world():
    small = Settings(seed=5, homes=2_000, phone_invites=900, trial_homes=800)
    first, second = build(small), build(small)
    pd.testing.assert_frame_equal(first.responses, second.responses)
    assert first.truth["change"] == second.truth["change"]


def test_from_nothing_to_findings(tmp_path, capsys):
    data, reports = str(tmp_path / "data"), tmp_path / "reports"
    assert main(["generate", "--data", data]) == 0
    assert main(["analyse", "--data", data, "--reports", str(reports)]) == 0
    printed = capsys.readouterr().out
    assert "As reported" in printed and "used" in printed
    text = (reports / "FINDINGS.md").read_text()
    assert not re.search(r"\bnan\b|\{", text)
    assert len(list(reports.glob("*.png"))) == 7  # the eighth needs the study
    for chart in reports.glob("*.png"):
        assert chart.name in text


def test_missing_files_are_a_message_not_a_crash(tmp_path, caplog):
    assert main(["analyse", "--data", str(tmp_path / "nowhere")]) == 1
    assert "Stopped" in caplog.text


def test_sample_size_command(capsys):
    assert main(["sample-size", "--homes", "25000"]) == 0
    assert "2,191 responses for +/-2%" in capsys.readouterr().out


def test_the_method_holds_up_in_other_worlds():
    runs = run(6, workers=1)
    summary = summarise(runs)
    assert summary.loc["raw", "false alarms"] == 1
    assert abs(summary.loc["adjusted", "average error (points)"]) < 1.5
    assert summary.loc["adjusted", "interval holds the truth"] >= 0.75
    assert summary.loc["raw", "average error (points)"] == pytest.approx(-6.7, abs=1.5)
