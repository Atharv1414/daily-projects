import pytest

from ae_admission_mlops.config import GateThresholds
from ae_admission_mlops.evaluation import Metrics
from ae_admission_mlops.gate import evaluate_gate


def metrics(auroc: float, ece: float = 0.01) -> Metrics:
    return Metrics(1000, 0.3, auroc, 0.7, 0.12, ece, 0.0, 0.7, 0.4)


GOOD = dict(
    candidate=metrics(0.90),
    baseline=metrics(0.85),
    subgroups={"age 80+": 0.78, "IMD quintile 1": 0.88},
    missing_rates={"news2": 0.02},
    thresholds=GateThresholds(),
)


def test_good_candidate_without_champion_is_promoted():
    decision = evaluate_gate(**GOOD)
    assert decision.promote
    assert decision.reason() == "all checks passed"


@pytest.mark.parametrize(
    ("override", "failing_check"),
    [
        ({"candidate": metrics(0.86)}, "beats_baseline"),
        ({"candidate": metrics(0.90, ece=0.05)}, "calibration"),
        ({"subgroups": {"age 0-17": 0.65}}, "subgroup_floor"),
        ({"missing_rates": {"news2": 0.12}}, "data_quality"),
    ],
)
def test_each_check_can_block_promotion(override, failing_check):
    decision = evaluate_gate(**{**GOOD, **override})
    assert not decision.promote
    assert [c.name for c in decision.failures] == [failing_check]


def test_inferior_candidate_is_rejected_against_champion():
    decision = evaluate_gate(
        **GOOD,
        champion=metrics(0.91),
        auc_difference_ci=(-0.02, -0.03, -0.01),
        champion_age_months=6,
    )
    assert [c.name for c in decision.failures] == ["non_inferior_to_champion"]


@pytest.mark.parametrize(
    ("ci", "champion_ece", "age", "promote"),
    [
        ((0.000, -0.004, 0.004), 0.01, 1, False),  # no reason to churn
        ((0.000, -0.004, 0.004), 0.01, 3, True),  # champion is stale
        ((0.000, -0.004, 0.004), 0.05, 1, True),  # champion badly calibrated
        ((0.010, 0.004, 0.016), 0.01, 1, True),  # significantly better
    ],
)
def test_worth_replacing_rule(ci, champion_ece, age, promote):
    decision = evaluate_gate(
        **GOOD,
        champion=metrics(0.90, ece=champion_ece),
        auc_difference_ci=ci,
        champion_age_months=age,
    )
    assert decision.promote is promote
