from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from weld_inspection_triage.conformal import (
    control_miss_rate,
    control_miss_rate_by_group,
    hoeffding_upper_bound,
    measure_miss_rate,
    naive_threshold,
    wilson_upper_bound,
)


def test_bounds_are_above_the_estimate_they_bound() -> None:
    for successes, n in ((5, 100), (0, 50), (25, 200)):
        mean = successes / n
        assert wilson_upper_bound(successes, n, 0.05) >= mean
        assert hoeffding_upper_bound(mean, n, 0.05) >= mean


def test_bounds_tighten_as_the_calibration_set_grows() -> None:
    small = wilson_upper_bound(10, 100, 0.05)
    large = wilson_upper_bound(100, 1000, 0.05)
    assert large < small


def test_wilson_is_tighter_than_hoeffding_for_small_skewed_counts() -> None:
    """Which is why it is the default: the calibration set holds hundreds of defects, not tens of
    thousands, and Hoeffding would force an inspection load nobody would accept."""
    successes, n = 8, 300
    assert wilson_upper_bound(successes, n, 0.05) < hoeffding_upper_bound(successes / n, n, 0.05)


def test_a_bound_with_no_data_promises_nothing() -> None:
    assert wilson_upper_bound(0, 0, 0.05) == 1.0
    assert hoeffding_upper_bound(0.0, 0, 0.05) == 1.0


@settings(max_examples=40, deadline=None)
@given(
    successes=st.integers(min_value=0, max_value=200),
    extra=st.integers(min_value=1, max_value=400),
)
def test_the_bound_is_always_a_probability(successes: int, extra: int) -> None:
    n = successes + extra
    bound = wilson_upper_bound(successes, n, 0.05)
    assert 0.0 <= bound <= 1.0
    assert bound >= successes / n


def test_control_keeps_the_promise_on_the_calibration_set(
    scores_and_labels: tuple[np.ndarray, np.ndarray],
) -> None:
    scores, labels = scores_and_labels
    result = control_miss_rate(scores, labels, max_miss_rate=0.10, delta=0.05)
    assert result.bound <= 0.10
    assert result.calibration_miss_rate <= 0.10
    assert 0.0 < result.calibration_inspection_rate <= 1.0


def test_a_stricter_promise_inspects_more(
    scores_and_labels: tuple[np.ndarray, np.ndarray],
) -> None:
    scores, labels = scores_and_labels
    strict = control_miss_rate(scores, labels, max_miss_rate=0.02, delta=0.05)
    loose = control_miss_rate(scores, labels, max_miss_rate=0.25, delta=0.05)
    assert strict.threshold < loose.threshold
    assert strict.calibration_inspection_rate > loose.calibration_inspection_rate


def test_more_confidence_inspects_more(
    scores_and_labels: tuple[np.ndarray, np.ndarray],
) -> None:
    careful = control_miss_rate(*scores_and_labels, max_miss_rate=0.10, delta=0.001)
    relaxed = control_miss_rate(*scores_and_labels, max_miss_rate=0.10, delta=0.2)
    assert careful.threshold <= relaxed.threshold


def test_the_controlled_threshold_is_never_looser_than_the_naive_one(
    scores_and_labels: tuple[np.ndarray, np.ndarray],
) -> None:
    """The whole argument for doing the harder thing: the bound costs inspections and buys a
    promise that holds rather than an estimate that might."""
    scores, labels = scores_and_labels
    controlled = control_miss_rate(scores, labels, max_miss_rate=0.10, delta=0.05)
    naive = naive_threshold(scores, labels, max_miss_rate=0.10)
    assert controlled.threshold <= naive


def test_with_no_defects_it_refuses_to_promise_and_inspects_everything() -> None:
    scores = np.linspace(0, 1, 100)
    labels = np.zeros(100, dtype=int)
    result = control_miss_rate(scores, labels, max_miss_rate=0.05, delta=0.05)
    assert result.inspects_everything
    assert result.threshold == 0.0


def test_an_impossible_promise_falls_back_to_inspecting_everything() -> None:
    """With twenty defects, even missing none bounds the rate above 1%: nothing can be promised,
    so the honest answer is to inspect the lot rather than quietly fail the guarantee."""
    rng = np.random.default_rng(1)
    labels = np.zeros(400, dtype=int)
    labels[:20] = 1
    scores = rng.random(400)
    result = control_miss_rate(scores, labels, max_miss_rate=0.01, delta=0.05)
    assert result.inspects_everything


def test_the_risk_is_monotone_in_the_threshold(
    scores_and_labels: tuple[np.ndarray, np.ndarray],
) -> None:
    """What lets a single pass over a grid find the laziest safe threshold."""
    scores, labels = scores_and_labels
    previous = -1.0
    for threshold in np.linspace(0, 1, 50):
        miss, _ = measure_miss_rate(scores, labels, threshold)
        assert miss >= previous - 1e-12
        previous = miss


def test_measuring_a_threshold_of_zero_inspects_everything(
    scores_and_labels: tuple[np.ndarray, np.ndarray],
) -> None:
    scores, labels = scores_and_labels
    miss, load = measure_miss_rate(scores, labels, 0.0)
    assert miss == 0.0
    assert load == pytest.approx(1.0)


def test_group_control_gives_each_group_its_own_threshold() -> None:
    rng = np.random.default_rng(2)
    n = 6_000
    group = np.where(rng.random(n) < 0.5, "thin", "thick")
    labels = (rng.random(n) < np.where(group == "thin", 0.12, 0.06)).astype(int)
    # The model is sharper on thick joints than on thin ones.
    noise = np.where(group == "thin", 0.30, 0.12)
    scores = np.clip(rng.normal(0.3, noise) + 0.25 * labels, 0, 1)

    grouped = control_miss_rate_by_group(
        scores, labels, group, max_miss_rate=0.10, delta=0.05, min_defects=20
    )
    assert set(grouped.thresholds) == {"thin", "thick"}
    assert grouped.threshold_for("thin") != grouped.threshold_for("thick")

    inspected = grouped.apply(scores, group)
    for band in ("thin", "thick"):
        mask = group == band
        missed = ((labels[mask] == 1) & ~inspected[mask]).sum() / labels[mask].sum()
        assert missed <= 0.12, f"{band} band missed too many"


def test_a_group_with_too_few_defects_falls_back_to_the_shared_threshold() -> None:
    rng = np.random.default_rng(3)
    n = 2_000
    group = np.where(np.arange(n) < 40, "rare", "common")
    labels = (rng.random(n) < 0.08).astype(int)
    scores = np.clip(rng.normal(0.3, 0.2, n) + 0.25 * labels, 0, 1)
    grouped = control_miss_rate_by_group(
        scores, labels, group, max_miss_rate=0.10, delta=0.05, min_defects=40
    )
    assert "rare" not in grouped.thresholds
    assert grouped.threshold_for("rare") == grouped.fallback.threshold


def test_scores_and_labels_must_line_up() -> None:
    with pytest.raises(ValueError):
        control_miss_rate(np.zeros(5), np.zeros(6), max_miss_rate=0.1, delta=0.05)
