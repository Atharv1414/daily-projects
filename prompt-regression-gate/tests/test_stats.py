from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from prompt_regression_gate.stats import (
    holm,
    majority,
    mcnemar_exact,
    paired_bootstrap,
    pass_hat_k,
    spearman,
    weighted_kappa,
    wilson,
)


def test_mcnemar_known_values():
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(5, 0) == pytest.approx(0.0625)  # 2 * 0.5**5
    assert mcnemar_exact(3, 3) == 1.0
    with pytest.raises(ValueError):
        mcnemar_exact(-1, 2)


def test_wilson_handles_extremes():
    lo, hi = wilson(0, 40)
    assert lo == 0.0 and 0.05 < hi < 0.1
    lo, hi = wilson(40, 40)
    assert hi == 1.0 and lo > 0.9
    assert wilson(0, 0) == (0.0, 1.0)


def test_kappa_perfect_chance_and_disagreement():
    a = [1, 2, 3, 4, 5, 3, 4]
    assert weighted_kappa(a, a) == pytest.approx(1.0)
    assert weighted_kappa([1, 5, 1, 5], [5, 1, 5, 1]) < 0
    with pytest.raises(ValueError):
        weighted_kappa([1, 6], [1, 2])


@given(st.lists(st.tuples(st.integers(1, 5), st.integers(1, 5)), min_size=2, max_size=60))
def test_kappa_is_bounded_and_symmetric(pairs):
    a, b = [x for x, _ in pairs], [y for _, y in pairs]
    k = weighted_kappa(a, b)
    assert -1.0 - 1e-9 <= k <= 1.0 + 1e-9
    assert k == pytest.approx(weighted_kappa(b, a))


def test_spearman_with_ties():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert spearman([1, 1, 1], [1, 2, 3]) == 0.0


def test_paired_bootstrap_interval_contains_the_mean_and_is_seeded():
    deltas = [0.1, -0.05, 0.0, 0.2, -0.1, 0.05] * 5
    m, lo, hi = paired_bootstrap(deltas, seed=3)
    assert lo <= m <= hi
    assert paired_bootstrap(deltas, seed=3) == (m, lo, hi)
    with pytest.raises(ValueError):
        paired_bootstrap([])


def test_holm_is_stricter_than_unadjusted():
    p = {"a": 0.001, "b": 0.03, "c": 0.04}
    assert holm(p, 0.05) == {"a"}  # 0.03 > 0.05/2, so b and c stop
    assert holm({"a": 0.01, "b": 0.02}, 0.05) == {"a", "b"}
    assert holm({}, 0.05) == set()


def test_pass_hat_k_and_majority():
    assert pass_hat_k([True, True, True]) and not pass_hat_k([True, False, True])
    assert not pass_hat_k([])
    assert majority([True, True, False]) and not majority([True, False])
