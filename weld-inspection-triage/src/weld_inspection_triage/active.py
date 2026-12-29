"""Which welds to send for a radiograph, when every label costs £38.

The shop can inspect a few thousand welds a year, not a hundred thousand. Choosing which ones to
inspect is the labelling budget problem, and the honest way to compare strategies is to run each
one with the same budget, the same batch size, the same model and several seeds, then look at what
the model can do on welds laid *after* the training period.

Every strategy here is written out rather than taken from a library, because the differences
between them are the point: they disagree about whether a label is worth buying for what it tells
you about the weld, or for what it tells you about the welds like it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np

from .models import GradientBoosted, Scorer, committee

QueryStrategy = Callable[["QueryContext"], np.ndarray]


@dataclass(frozen=True)
class QueryContext:
    """Everything a strategy may look at. Labels of the pool are deliberately absent."""

    features: np.ndarray
    labelled: np.ndarray
    pool: np.ndarray
    labels_so_far: np.ndarray
    batch_size: int
    model: Scorer | None
    rng: np.random.Generator
    committee_size: int = 5
    seed: int = 0


def _take(scores: np.ndarray, pool: np.ndarray, batch_size: int) -> np.ndarray:
    """The `batch_size` pool rows with the highest score."""
    size = min(batch_size, pool.size)
    chosen = np.argpartition(-scores, size - 1)[:size] if size < scores.size else np.arange(size)
    return pool[chosen]


def random_sampling(context: QueryContext) -> np.ndarray:
    """The baseline that has to be beaten. It is better than it looks: it never over-samples one
    corner of the process, and the labels it buys are a fair estimate of the defect rate."""
    size = min(context.batch_size, context.pool.size)
    return context.rng.choice(context.pool, size=size, replace=False)


def uncertainty_sampling(context: QueryContext) -> np.ndarray:
    """Welds the model is least sure about: probability nearest a half."""
    if context.model is None:
        return random_sampling(context)
    probabilities = context.model.predict_proba(context.features[context.pool])
    return _take(-np.abs(probabilities - 0.5), context.pool, context.batch_size)


def positive_sampling(context: QueryContext) -> np.ndarray:
    """Welds most likely to be defective.

    Not a classical active-learning rule at all, but it is what a quality manager would ask for,
    and with a 4% defect rate it buys far more positives per pound than uncertainty does. Whether
    that makes a better model is an empirical question, which is why it is in the comparison.
    """
    if context.model is None:
        return random_sampling(context)
    probabilities = context.model.predict_proba(context.features[context.pool])
    return _take(probabilities, context.pool, context.batch_size)


def query_by_committee(context: QueryContext) -> np.ndarray:
    """Welds a bagged committee disagrees about: variance of the members' probabilities."""
    if context.labels_so_far.sum() < 5:
        return random_sampling(context)
    members = committee(
        context.features[context.labelled],
        context.labels_so_far,
        context.committee_size,
        context.seed,
    )
    predictions = np.column_stack(
        [member.predict_proba(context.features[context.pool]) for member in members]
    )
    return _take(predictions.var(axis=1), context.pool, context.batch_size)


def _squared_distances(left: np.ndarray, right: np.ndarray) -> np.ndarray:
    """Pairwise squared distances via dot products.

    The readable version — broadcasting a subtraction — allocates rows x columns x features
    floats, which for a seventy-thousand-weld pool is billions of numbers and takes the process
    down. Expanding the square into |a|^2 + |b|^2 - 2ab keeps it to one matrix multiply.
    """
    left_norms = np.einsum("ij,ij->i", left, left)
    right_norms = np.einsum("ij,ij->i", right, right)
    cross = left @ right.T
    return np.maximum(left_norms[:, None] + right_norms[None, :] - 2.0 * cross, 0.0)


#: Pool rows considered per round by the distance-based strategies. Every extra candidate costs a
#: row in a matrix multiply, and a random sample of this size picks the same welds in practice.
CANDIDATE_SAMPLE = 8_000


def diversity_sampling(context: QueryContext) -> np.ndarray:
    """k-centre greedy: cover the process space, whatever the model thinks.

    Each pick is the candidate furthest from everything already labelled, so a batch spreads out
    instead of crowding one region. Distances are kept as a running minimum, so each pick costs
    one pass over the candidates rather than a fresh pairwise computation.
    """
    size = min(context.batch_size, context.pool.size)
    candidates = context.pool
    if candidates.size > CANDIDATE_SAMPLE:
        candidates = context.rng.choice(candidates, size=CANDIDATE_SAMPLE, replace=False)

    # Standardising first, or the current in amps swamps the gas flow in litres a minute.
    centre = context.features[context.labelled].mean(axis=0)
    spread = context.features[context.labelled].std(axis=0)
    spread[spread == 0] = 1.0
    candidate_scaled = (context.features[candidates] - centre) / spread
    labelled_scaled = (context.features[context.labelled] - centre) / spread

    nearest = np.full(candidate_scaled.shape[0], np.inf)
    block = 4096
    for start in range(0, labelled_scaled.shape[0], block):
        chunk = labelled_scaled[start : start + block]
        nearest = np.minimum(nearest, _squared_distances(candidate_scaled, chunk).min(axis=1))

    picked: list[int] = []
    for _ in range(size):
        choice = int(np.argmax(nearest))
        picked.append(choice)
        extra = _squared_distances(candidate_scaled, candidate_scaled[choice : choice + 1])[:, 0]
        nearest = np.minimum(nearest, extra)
        nearest[choice] = -1.0
    return candidates[np.array(picked)]


def uncertainty_with_diversity(context: QueryContext) -> np.ndarray:
    """Uncertainty first, then spread: take the most uncertain welds, then thin them by distance.

    The fix for uncertainty sampling's real failing — it buys sixty nearly identical welds from
    one batch, and the sixtieth teaches nothing the first did not.
    """
    if context.model is None:
        return random_sampling(context)
    probabilities = context.model.predict_proba(context.features[context.pool])
    shortlist_size = min(context.pool.size, context.batch_size * 4)
    shortlist = np.argpartition(np.abs(probabilities - 0.5), shortlist_size - 1)[:shortlist_size]

    inner = QueryContext(
        features=context.features,
        labelled=context.labelled,
        pool=context.pool[shortlist],
        labels_so_far=context.labels_so_far,
        batch_size=context.batch_size,
        model=None,
        rng=context.rng,
        committee_size=context.committee_size,
        seed=context.seed,
    )
    return diversity_sampling(inner)


STRATEGIES: dict[str, QueryStrategy] = {
    "random": random_sampling,
    "uncertainty": uncertainty_sampling,
    "positive": positive_sampling,
    "committee": query_by_committee,
    "diversity": diversity_sampling,
    "uncertainty+diversity": uncertainty_with_diversity,
}


@dataclass
class LabellingRun:
    """What one strategy achieved, round by round."""

    strategy: str
    seed: int
    labels_used: list[int] = field(default_factory=list)
    average_precision: list[float] = field(default_factory=list)
    roc_auc: list[float] = field(default_factory=list)
    positives_bought: list[int] = field(default_factory=list)

    def as_rows(self) -> list[dict[str, float | str | int]]:
        return [
            {
                "strategy": self.strategy,
                "seed": self.seed,
                "labels": labels,
                "average_precision": ap,
                "roc_auc": auc,
                "positives": positives,
            }
            for labels, ap, auc, positives in zip(
                self.labels_used,
                self.average_precision,
                self.roc_auc,
                self.positives_bought,
                strict=True,
            )
        ]


def run_labelling_experiment(
    strategy_name: str,
    features: np.ndarray,
    truth: np.ndarray,
    pool_rows: np.ndarray,
    test_rows: np.ndarray,
    *,
    initial_labels: int,
    budget: int,
    batch_size: int,
    seed: int,
    committee_size: int = 5,
    evaluate: Callable[[np.ndarray, np.ndarray], tuple[float, float]],
) -> LabellingRun:
    """Buy labels one batch at a time, refitting after each, and score on the future test set.

    `truth` is the full label vector: the experiment reveals an entry only when a strategy decides
    to buy it, which is what paying for a radiograph amounts to.
    """
    strategy = STRATEGIES[strategy_name]
    rng = np.random.default_rng(seed)

    # The first batch is random for every strategy: with nothing labelled there is nothing to be
    # uncertain about, and starting them from the same place makes the comparison about the
    # strategy rather than about who got the luckier opening.
    start = rng.choice(pool_rows, size=min(initial_labels, pool_rows.size), replace=False)
    labelled = np.array(sorted(start.tolist()))
    pool = np.array(sorted(set(pool_rows.tolist()) - set(labelled.tolist())))

    run = LabellingRun(strategy=strategy_name, seed=seed)
    model: Scorer | None = None

    while True:
        labels = truth[labelled]
        if labels.sum() >= 3 and labels.sum() < labels.size:
            model = GradientBoosted(random_state=seed).fit(features[labelled], labels)
            scores = model.predict_proba(features[test_rows])
            average_precision, roc_auc = evaluate(truth[test_rows], scores)
        else:
            model = None
            average_precision, roc_auc = float("nan"), float("nan")

        run.labels_used.append(int(labelled.size))
        run.average_precision.append(average_precision)
        run.roc_auc.append(roc_auc)
        run.positives_bought.append(int(labels.sum()))

        if labelled.size >= budget or pool.size == 0:
            break

        remaining = min(batch_size, budget - labelled.size, pool.size)
        context = QueryContext(
            features=features,
            labelled=labelled,
            pool=pool,
            labels_so_far=labels,
            batch_size=remaining,
            model=model,
            rng=rng,
            committee_size=committee_size,
            seed=seed,
        )
        chosen = np.asarray(strategy(context))
        labelled = np.array(sorted(set(labelled.tolist()) | set(chosen.tolist())))
        pool = np.array(sorted(set(pool.tolist()) - set(chosen.tolist())))

    return run


def labels_to_reach(run: LabellingRun, target: float) -> int | None:
    """How many labels the run needed before its average precision first reached `target`."""
    for labels, score in zip(run.labels_used, run.average_precision, strict=True):
        if not np.isnan(score) and score >= target:
            return labels
    return None


def summarise_runs(runs: Sequence[LabellingRun]) -> dict[str, dict[str, float]]:
    """Mean score at each budget, averaged over seeds, per strategy."""
    summary: dict[str, dict[str, float]] = {}
    for run in runs:
        bucket = summary.setdefault(run.strategy, {})
        for labels, score in zip(run.labels_used, run.average_precision, strict=True):
            key = str(labels)
            bucket[key] = bucket.get(key, 0.0) + (0.0 if np.isnan(score) else score)
    counts: dict[str, int] = {}
    for run in runs:
        counts[run.strategy] = counts.get(run.strategy, 0) + 1
    for strategy, bucket in summary.items():
        for key in bucket:
            bucket[key] /= counts[strategy]
    return summary
