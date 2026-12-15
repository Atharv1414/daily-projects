import json

import numpy as np
import pandas as pd
import pytest

from retention_uplift import cli
from retention_uplift.cleaning import clean
from retention_uplift.generator import generate_agent_log
from retention_uplift.observational import naive_difference
from retention_uplift.pipeline import Group, best_share, call_list, top_share
from retention_uplift.reporting import metrics, write_all


def test_model_is_chosen_on_validation_not_on_test(study):
    assert study.chosen == study.selection.iloc[0]["model"]
    assert study.selection["validation_qini"].is_monotonic_decreasing


def test_offering_to_everyone_loses_money(study):
    everyone = study.policies.set_index("policy").loc["Offer to everyone"]
    assert everyone["share_offered"] == 1
    assert everyone["high"] < 0
    assert everyone["true_profit_per_1000"] < 0


def test_nothing_beats_perfect_knowledge(study):
    true = study.policies["true_profit_per_1000"]
    assert true.iloc[-1] == true.max()


def test_profit_curve_starts_at_zero_and_ends_at_offering_everyone(study):
    curve = study.profit_by_share
    assert curve[["uplift", "churn_risk"]].iloc[0].eq(0).all()
    everyone = study.policies.iloc[0]["profit_per_1000"]
    assert curve["uplift"].iloc[-1] == pytest.approx(everyone)
    assert curve["churn_risk"].iloc[-1] == pytest.approx(everyone)


def test_call_list_is_sorted_profitable_and_can_be_limited(study):
    calls = call_list(study)
    assert (calls["expected_gain_gbp"] > 0).all()
    assert calls["expected_gain_gbp"].is_monotonic_decreasing
    assert calls["customer_id"].is_unique
    assert len(call_list(study, limit=5)) == 5


def test_best_share_finds_the_peak():
    score = np.arange(100, 0, -1).astype(float)
    terms = np.where(np.arange(100) < 30, 1.0, -1.0)
    assert best_share(score, None, terms) == 0.30
    assert best_share(score, None, -np.ones(100)) == 0.0
    assert top_share(score, 0.3).sum() == 30


def test_old_log_misleads_and_adjustment_helps(study):
    table = study.observational.set_index("source")
    truth = table["true_effect"].iloc[0]
    simple = table.loc["Agent log, simple comparison"]
    adjusted = table.loc["Agent log, adjusted"]
    assert truth > 0 > simple["high"]
    assert abs(adjusted["estimate"] - truth) < abs(simple["estimate"] - truth) / 2


def test_agent_log_bias_has_the_expected_sign():
    group = Group.of(clean(generate_agent_log(8_000, 4).raw)[0])
    assert naive_difference(group.t, group.y).high < 0


def test_report_files_are_complete_and_consistent(study, tmp_path):
    files = {p.name for p in write_all(study, tmp_path)}
    assert len([f for f in files if f.endswith(".png")]) == 6
    saved = json.loads((tmp_path / "metrics.json").read_text())
    assert saved == json.loads(json.dumps(metrics(study)))
    text = (tmp_path / "report.md").read_text()
    assert study.chosen in text
    assert "nan" not in text.lower()


def test_cli_check_and_errors(capsys):
    assert cli.main(["--customers", "3000", "check"]) == 0
    assert "exact repeats" in capsys.readouterr().out
    assert cli.main(["--customers", "10", "check"]) == 1
    assert "1,000" in capsys.readouterr().err


def test_robustness_repeats_with_different_pilots(tmp_path, capsys):
    out = tmp_path / "r.csv"
    args = ["--customers", "4000", "robustness", "--repeats", "2", "--out", str(out)]
    assert cli.main(args) == 0
    frame = pd.read_csv(out)
    assert frame["seed"].nunique() == 2
    assert (frame["best_possible"] >= frame[["uplift_profit", "risk_profit"]].max(axis=1)).all()
    assert "of 2 pilots" in capsys.readouterr().out
