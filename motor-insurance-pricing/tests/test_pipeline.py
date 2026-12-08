from __future__ import annotations

import json

import pytest

from motor_insurance_pricing.cli import main
from motor_insurance_pricing.features import random_split_leakage
from motor_insurance_pricing.reporting import write_report


def test_temporal_split_never_mixes_years(split, small_settings):
    assert set(split.train["policy_year"]) == set(small_settings.train_years)
    assert set(split.validation["policy_year"]) == {small_settings.validation_year}
    assert set(split.test["policy_year"]) == {small_settings.test_year}
    assert len(split.train) + len(split.validation) + len(split.test) > 0


def test_random_split_would_leak_policyholders(split):
    import pandas as pd

    frame = pd.concat([split.train, split.validation, split.test])
    assert random_split_leakage(frame, seed=1) > 0.5


def test_study_models_beat_the_book_average(study):
    m = study.test_metrics.set_index("model")
    for name in ("GLM", "GBM", "current tariff"):
        assert m.loc[name, "gini"] > m.loc["book average", "gini"] + 0.05
        assert m.loc[name, "poisson_deviance"] < m.loc["book average", "poisson_deviance"]


def test_study_glm_beats_current_tariff(study):
    # Gini on one year of a small book is noisy, so assert on the less noisy deviance and on
    # closeness to the true frequency, which only a synthetic study can measure.
    m = study.test_metrics.set_index("model")
    assert m.loc["GLM", "poisson_deviance"] < m.loc["current tariff", "poisson_deviance"]
    assert study.truth_correlation["GLM"] > study.truth_correlation["current tariff"] + 0.05


def test_study_models_are_calibrated_on_unseen_year(study):
    m = study.test_metrics.set_index("model")
    for name in ("GLM", "GBM"):
        assert 0.85 < m.loc[name, "actual_to_expected"] < 1.15


def test_intervals_contain_their_estimates(study):
    for interval in study.intervals.values():
        assert interval.low <= interval.estimate <= interval.high


def test_report_files_are_written(study, tmp_path):
    paths = write_report(study, tmp_path)
    for key in ("lorenz", "calibration", "dislocation", "double_lift_gbm_glm"):
        assert paths[key].stat().st_size > 5_000
    metrics = json.loads(paths["metrics"].read_text())
    assert {r["model"] for r in metrics["test"]} == {"book average", "current tariff", "GLM", "GBM"}
    assert "GLM frequency relativities" in paths["report"].read_text()


def test_cli_data_command_writes_csvs(tmp_path, capsys):
    assert main(["data", "--policies", "300", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "policies.csv").exists() and (tmp_path / "claims.csv").exists()
    assert "policy rows" in capsys.readouterr().out


def test_cli_reports_bad_settings_cleanly(tmp_path, capsys):
    assert main(["run", "--policies", "50", "--out", str(tmp_path)]) == 2
    assert "error:" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["run"])
def test_cli_run_end_to_end(tmp_path, capsys, command):
    code = main([command, "--policies", "1500", "--bootstrap", "5", "--out", str(tmp_path)])
    assert code == 0
    out = capsys.readouterr().out
    assert "gini gain GLM - current tariff" in out
    assert (tmp_path / "report.md").exists()
