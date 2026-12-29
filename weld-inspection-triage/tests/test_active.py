from __future__ import annotations

import numpy as np
import pytest

from weld_inspection_triage.active import (
    STRATEGIES,
    QueryContext,
    labels_to_reach,
    run_labelling_experiment,
    summarise_runs,
)
from weld_inspection_triage.evaluation import score_pair
from weld_inspection_triage.models import GradientBoosted


@pytest.fixture
def pool_problem() -> tuple[np.ndarray, np.ndarray]:
    """A small, learnable problem: two informative columns and a 12% positive rate."""
    rng = np.random.default_rng(0)
    features = rng.normal(size=(3_000, 6))
    logit = -2.6 + 1.9 * features[:, 0] + 1.4 * features[:, 1] * (features[:, 0] > 0)
    labels = (rng.random(3_000) < 1 / (1 + np.exp(-logit))).astype(int)
    return features, labels


def _context(
    features: np.ndarray,
    labels: np.ndarray,
    labelled: np.ndarray,
    *,
    with_model: bool = True,
    batch_size: int = 20,
) -> QueryContext:
    model = None
    if with_model:
        model = GradientBoosted(max_iter=40).fit(features[labelled], labels[labelled])
    pool = np.setdiff1d(np.arange(len(labels)), labelled)
    return QueryContext(
        features=features,
        labelled=labelled,
        pool=pool,
        labels_so_far=labels[labelled],
        batch_size=batch_size,
        model=model,
        rng=np.random.default_rng(1),
        seed=1,
    )


@pytest.mark.parametrize("name", sorted(STRATEGIES))
def test_every_strategy_returns_the_batch_it_was_asked_for(
    name: str, pool_problem: tuple[np.ndarray, np.ndarray]
) -> None:
    features, labels = pool_problem
    labelled = np.arange(200)
    chosen = STRATEGIES[name](_context(features, labels, labelled))
    assert len(chosen) == 20
    assert len(set(chosen.tolist())) == 20
    assert not set(chosen.tolist()) & set(labelled.tolist()), "a labelled weld was bought twice"


@pytest.mark.parametrize("name", sorted(STRATEGIES))
def test_every_strategy_copes_with_no_model_yet(
    name: str, pool_problem: tuple[np.ndarray, np.ndarray]
) -> None:
    """The first batch has nothing to be uncertain about."""
    features, labels = pool_problem
    chosen = STRATEGIES[name](_context(features, labels, np.arange(50), with_model=False))
    assert len(chosen) == 20


@pytest.mark.parametrize("name", sorted(STRATEGIES))
def test_a_strategy_cannot_ask_for_more_than_the_pool_holds(
    name: str, pool_problem: tuple[np.ndarray, np.ndarray]
) -> None:
    features, labels = pool_problem
    labelled = np.arange(len(labels) - 5)
    chosen = STRATEGIES[name](_context(features, labels, labelled, batch_size=50))
    assert len(chosen) <= 5


def test_uncertainty_buys_welds_near_the_middle_of_the_scores(
    pool_problem: tuple[np.ndarray, np.ndarray],
) -> None:
    features, labels = pool_problem
    labelled = np.arange(400)
    context = _context(features, labels, labelled)
    chosen = STRATEGIES["uncertainty"](context)
    assert context.model is not None
    chosen_scores = context.model.predict_proba(features[chosen])
    pool_scores = context.model.predict_proba(features[context.pool])
    assert np.abs(chosen_scores - 0.5).max() <= np.abs(pool_scores - 0.5).mean()


def test_positive_sampling_buys_far_more_defects_than_random(
    pool_problem: tuple[np.ndarray, np.ndarray],
) -> None:
    features, labels = pool_problem
    labelled = np.arange(400)
    context = _context(features, labels, labelled, batch_size=100)
    targeted = labels[STRATEGIES["positive"](context)].mean()
    at_random = labels[STRATEGIES["random"](context)].mean()
    assert targeted > at_random * 1.5


def test_diversity_spreads_further_than_random(
    pool_problem: tuple[np.ndarray, np.ndarray],
) -> None:
    features, labels = pool_problem
    labelled = np.arange(200)
    context = _context(features, labels, labelled, batch_size=30)
    spread_out = features[STRATEGIES["diversity"](context)]
    scattered = features[STRATEGIES["random"](context)]
    assert np.linalg.norm(spread_out, axis=1).mean() > np.linalg.norm(scattered, axis=1).mean()


def test_an_experiment_buys_exactly_its_budget(
    pool_problem: tuple[np.ndarray, np.ndarray],
) -> None:
    features, labels = pool_problem
    run = run_labelling_experiment(
        "uncertainty",
        features,
        labels,
        np.arange(2_400),
        np.arange(2_400, 3_000),
        initial_labels=200,
        budget=600,
        batch_size=200,
        seed=0,
        evaluate=score_pair,
    )
    assert run.labels_used == [200, 400, 600]
    assert all(0.0 <= score <= 1.0 for score in run.average_precision)


def test_a_strategy_that_learns_beats_one_that_does_not(
    pool_problem: tuple[np.ndarray, np.ndarray],
) -> None:
    features, labels = pool_problem
    runs = [
        run_labelling_experiment(
            strategy,
            features,
            labels,
            np.arange(2_400),
            np.arange(2_400, 3_000),
            initial_labels=200,
            budget=800,
            batch_size=200,
            seed=0,
            evaluate=score_pair,
        )
        for strategy in ("uncertainty", "random")
    ]
    assert runs[0].average_precision[-1] > 0.0
    assert runs[0].positives_bought[-1] >= runs[1].positives_bought[-1]


def test_labels_to_reach_finds_the_first_budget_that_cleared_the_bar() -> None:
    from weld_inspection_triage.active import LabellingRun

    run = LabellingRun(
        strategy="uncertainty",
        seed=0,
        labels_used=[200, 400, 600],
        average_precision=[0.1, 0.3, 0.4],
        roc_auc=[0.6, 0.7, 0.75],
        positives_bought=[20, 50, 80],
    )
    assert labels_to_reach(run, 0.25) == 400
    assert labels_to_reach(run, 0.9) is None
    assert len(run.as_rows()) == 3


def test_summarising_averages_over_seeds() -> None:
    from weld_inspection_triage.active import LabellingRun

    runs = [
        LabellingRun("random", seed, [100], [0.2 + 0.1 * seed], [0.6], [10]) for seed in range(3)
    ]
    summary = summarise_runs(runs)
    assert summary["random"]["100"] == pytest.approx(0.3)
