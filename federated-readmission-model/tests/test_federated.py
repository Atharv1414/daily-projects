from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from federated_readmission.config import FederatedConfig, PrivacyConfig
from federated_readmission.evaluation import auroc
from federated_readmission.federated import (
    Site,
    threshold_for,
    train_alone,
    train_federated,
    train_private,
)

QUICK = FederatedConfig(rounds=6, batch_size=32)


def test_secure_and_plain_training_give_the_same_model(sites, model, start):
    plan = replace(QUICK, participation=0.85)
    plain = train_federated(sites, model, start, plan, 1)
    secure = train_federated(sites, model, start, replace(plan, secure=True), 1)
    np.testing.assert_array_equal(plain.params, secure.params)
    assert secure.bytes_per_trust > plain.bytes_per_trust


def test_private_training_is_the_same_through_the_protocol(sites, model, start):
    plan = PrivacyConfig(steps=4)
    plain = train_private(sites, model, start, plan, 1, 0.9)
    secure = train_private(sites, model, start, plan, 1, 0.9, secure=True)
    np.testing.assert_array_equal(plain.params, secure.params)


def test_one_full_batch_step_everywhere_equals_a_pooled_step(sites, model, start):
    """Weighted by patients, averaging single steps is exactly a step on all records."""
    plan = FederatedConfig(rounds=1, batch_size=10**6, weight_decay=0)
    shared = train_federated(sites, model, start, plan, 0).params
    x, y = np.vstack([s.x for s in sites]), np.concatenate([s.y for s in sites])
    pooled = start - plan.learning_rate * model.gradient(start, x, y)
    np.testing.assert_allclose(shared, pooled, atol=1e-6)


def test_training_learns_something(sites, model, start, network):
    result = train_federated(sites, model, start, replace(QUICK, rounds=25), 1)
    x, y = np.vstack([s.x for s in sites]), np.concatenate([s.y for s in sites])
    assert np.mean(model.losses(result.params, x, y)) < np.mean(model.losses(start, x, y)) - 0.005
    assert auroc(y, model.logits(result.params, x)) > 0.63


def test_rounds_with_too_few_trusts_are_skipped(sites, model, start):
    result = train_federated(sites, model, start, replace(QUICK, participation=0.3), 1)
    assert result.skipped == 6
    np.testing.assert_array_equal(result.params, start)


def test_the_proximal_term_keeps_local_models_close(sites, model, start):
    def drift(proximal: float) -> float:
        plan = replace(QUICK, local_epochs=5, proximal=proximal)
        return float(
            np.linalg.norm(
                sites[0].local_update(model, start, plan, np.random.default_rng(0)) - start
            )
        )

    assert drift(1.0) < drift(0.0)


def test_private_result_reports_what_it_spent(sites, model, start):
    result = train_private(sites, model, start, PrivacyConfig(steps=3, epsilon=0.5), 1)
    assert 0.49 < result.epsilon <= 0.5
    assert result.noise > 0


def test_enough_noise_even_with_the_fewest_trusts(sites, model, start):
    """Eight slices of noise must add up to the full amount."""
    plan, noise = PrivacyConfig(), 3.0
    nobody = [Site("empty", s.x[:0], s.y[:0]) for s in sites[: plan.min_trusts]]
    rng = np.random.default_rng(0)
    totals = [
        sum(site.private_sum(model, start, plan, noise, rng) for site in nobody) for _ in range(40)
    ]
    assert np.std(totals) == pytest.approx(noise * plan.clip, rel=0.03)
    assert threshold_for(len(sites)) >= plan.min_trusts


def test_private_training_refuses_unsafe_settings(sites, model, start):
    with pytest.raises(ValueError, match="at least 8"):
        train_private(sites[:5], model, start, PrivacyConfig(min_trusts=8, steps=1), 1)
    with pytest.raises(ValueError, match="too little noise"):
        train_private(sites, model, start, PrivacyConfig(min_trusts=11, steps=1), 1)


@pytest.mark.parametrize("sites_, needed", [(2, 2), (3, 2), (5, 4), (12, 8)])
def test_threshold_is_always_a_majority(sites_, needed):
    assert threshold_for(sites_) == needed
    assert needed * 2 > sites_


def test_training_alone_keeps_the_best_round(sites, model, start):
    check = (sites[1].x, sites[1].y)
    params = train_alone([sites[0]], model, start, replace(QUICK, rounds=15), 1, check)
    assert np.mean(model.losses(params, *check)) <= np.mean(model.losses(start, *check))
