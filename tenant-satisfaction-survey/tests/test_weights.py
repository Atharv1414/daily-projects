import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tenant_satisfaction_survey.planning import margin, required_margin, required_responses
from tenant_satisfaction_survey.weights import (
    design_effect,
    difference,
    proportion,
    rake,
)


@pytest.mark.parametrize(
    ("homes", "responses"),
    [
        (1_000, 278), (1_500, 306), (2_000, 323), (2_500, 485), (3_000, 501), (5_000, 536),
        (7_500, 556), (10_000, 965), (15_000, 997), (20_000, 1_014), (25_000, 2_191),
        (50_000, 2_291), (100_000, 2_345),
    ],
)  # fmt: skip
def test_sample_sizes_match_the_regulators_own_table(homes, responses):
    assert abs(required_responses(homes) - responses) <= 1


def test_weights_raise_the_sample_needed_but_never_past_everyone():
    assert required_responses(14_800, design_effect=1.5) > required_responses(14_800)
    assert required_responses(150, design_effect=30) <= 150


def test_asking_everyone_leaves_no_margin():
    assert margin(5_000, 5_000, 0.6) == 0
    assert margin(996, 14_800, 0.5) == pytest.approx(required_margin(14_800), abs=0.0005)


def people(**columns):
    return pd.DataFrame(columns)


def test_raking_matches_every_margin():
    rng = np.random.default_rng(1)
    everyone = people(
        a=rng.choice(list("xyz"), 5_000, p=[0.6, 0.3, 0.1]), b=rng.integers(0, 2, 5_000)
    )
    keen = np.where(everyone["a"] == "z", 0.5, 0.1) * np.where(everyone["b"] == 1, 0.4, 1)
    some = everyone[rng.random(5_000) < keen]
    weights = rake(some, everyone, ("a", "b"))
    assert weights.mean() == pytest.approx(1)
    for margin_name in ("a", "b"):
        got = pd.Series(weights).groupby(some[margin_name].to_numpy()).sum() / weights.sum()
        want = everyone[margin_name].value_counts(normalize=True)
        assert (got - want).abs().max() < 1e-4


def test_raking_refuses_a_group_nobody_answered_from():
    with pytest.raises(ValueError, match="no responses"):
        rake(people(a=["x", "x"]), people(a=["x", "y"]), ("a",))


def test_no_one_person_speaks_for_a_street():
    everyone = people(a=["x"] * 500 + ["y"] * 500)
    some = people(a=["x"] * 199 + ["y"])
    assert rake(some, everyone, ("a",), cap=5).max() < 5.2 * 1.1


@settings(max_examples=60, deadline=None)
@given(st.lists(st.floats(0.05, 20), min_size=2, max_size=60))
def test_design_effect_is_one_only_for_equal_weights(values):
    effect = design_effect(np.array(values))
    assert 1 - 1e-9 <= effect <= len(values) + 1e-9
    assert design_effect(np.full(len(values), values[0])) == pytest.approx(1)


def test_a_plain_share_has_the_textbook_interval():
    e = proportion(np.array([1] * 60 + [0] * 40))
    assert e.value == pytest.approx(0.6)
    assert e.standard_error == pytest.approx(np.sqrt(0.24 / 99))


def test_difference_adds_uncertainty():
    a, b = proportion(np.array([1, 0] * 50)), proportion(np.array([1, 1, 0, 0] * 50))
    assert difference(a, b).standard_error > max(a.standard_error, b.standard_error)
