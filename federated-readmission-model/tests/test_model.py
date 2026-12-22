from __future__ import annotations

import numpy as np
import pytest


@pytest.fixture
def batch(sites):
    return sites[0].x[:40], sites[0].y[:40]


@pytest.fixture
def params(model, rng):
    return rng.normal(0, 0.3, model.size)


def test_gradient_matches_finite_differences(model, params, batch, rng):
    x, y = batch
    gradient = model.gradient(params, x, y)
    for index in rng.choice(model.size, 25, replace=False):
        nudge = np.zeros(model.size)
        nudge[index] = 1e-5
        up, down = (np.mean(model.losses(params + s * nudge, x, y)) for s in (1, -1))
        assert gradient[index] == pytest.approx((up - down) / 2e-5, abs=1e-7)


def test_patient_gradients_average_to_the_batch_gradient(model, params, batch):
    each = model.patient_gradients(params, *batch)
    np.testing.assert_allclose(each.mean(0), model.gradient(params, *batch), atol=1e-12)


@pytest.mark.parametrize("clip", [0.01, 0.5, 1e6])
def test_fast_clipping_matches_the_obvious_way(model, params, batch, clip):
    each = model.patient_gradients(params, *batch)
    lengths = np.linalg.norm(each, axis=1, keepdims=True)
    expected = (each * np.minimum(1, clip / lengths)).sum(0)
    np.testing.assert_allclose(model.clipped_sum(params, *batch, clip), expected, atol=1e-10)


def test_one_patient_moves_the_clipped_sum_by_at_most_the_clip(model, params, batch):
    x, y = batch
    with_all = model.clipped_sum(params, x, y, 0.2)
    for left_out in range(10):
        keep = np.arange(len(y)) != left_out
        without = model.clipped_sum(params, x[keep], y[keep], 0.2)
        assert np.linalg.norm(with_all - without) <= 0.2 + 1e-12


def test_empty_batch_and_wrong_size(model, params):
    empty = model.clipped_sum(params, np.zeros((0, model.inputs)), np.zeros(0), 1.0)
    assert not empty.any()
    with pytest.raises(ValueError, match="parameters"):
        model.split(np.zeros(3))
