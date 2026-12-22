"""Training across trusts. Patient records stay inside `Site`; only sums ever leave."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from .config import FederatedConfig, PrivacyConfig
from .data import Trust
from .features import to_labels, to_matrix
from .model import Network
from .privacy import epsilon_spent, noise_for
from .secure_aggregation import AggregationError, decode, encode, secure_sum

log = logging.getLogger(__name__)


@dataclass
class Site:
    """One trust's machine."""

    name: str
    x: np.ndarray = field(repr=False)
    y: np.ndarray = field(repr=False)

    @classmethod
    def from_trust(cls, trust: Trust) -> Site:
        return cls(trust.name, to_matrix(trust.train), to_labels(trust.train))

    def local_update(
        self, model: Network, start: np.ndarray, config: FederatedConfig, rng: np.random.Generator
    ) -> np.ndarray:
        """A few passes of ordinary SGD from the shared model."""
        params = start.copy()
        for _ in range(config.local_epochs):
            order = rng.permutation(len(self.y))
            for begin in range(0, len(order), config.batch_size):
                batch = order[begin : begin + config.batch_size]
                gradient = model.gradient(params, self.x[batch], self.y[batch])
                gradient += config.weight_decay * params + config.proximal * (params - start)
                params -= config.learning_rate * gradient
        return params

    def private_sum(
        self,
        model: Network,
        params: np.ndarray,
        config: PrivacyConfig,
        noise: float,
        rng: np.random.Generator,
    ) -> np.ndarray:
        """Clipped gradients of a random few patients, plus this trust's share of the noise."""
        chosen = rng.uniform(size=len(self.y)) < config.sampling_rate
        total = model.clipped_sum(params, self.x[chosen], self.y[chosen], config.clip)
        share = noise * config.clip / np.sqrt(config.min_trusts)
        return total + rng.normal(0, share, model.size)


@dataclass(frozen=True)
class TrainingResult:
    params: np.ndarray
    rounds: int
    skipped: int = 0
    epsilon: float | None = None
    noise: float | None = None
    bytes_per_trust: int = 0


def threshold_for(sites: int) -> int:
    """Two thirds: enough to survive a few dropouts, too many to collude quietly."""
    return max(sites // 2 + 1, -(-2 * sites // 3))


def add_up(
    vectors: dict[int, np.ndarray], online: set[int], threshold: int, secure: bool
) -> tuple[np.ndarray, int]:
    """Sum over online trusts, and the bytes each one sent. The insecure path does the same
    integer arithmetic without masks, so experiments can use it and get identical models."""
    encoded = {index: encode(vector, len(vectors)) for index, vector in vectors.items()}
    if secure:
        offline = frozenset(set(vectors) - online)
        total, transcript = secure_sum(encoded, threshold, offline)
        return decode(total), transcript.bytes_per_trust
    if len(online) < threshold:
        raise AggregationError(f"{len(online)} trusts left, {threshold} needed")
    total = np.sum([encoded[index] for index in sorted(online)], axis=0, dtype=np.uint64)
    return decode(total), 8 * len(total)


def _online(count: int, chance: float, rng: np.random.Generator) -> set[int]:
    return {index for index in range(count) if rng.uniform() < chance}


def train_federated(
    sites: list[Site],
    model: Network,
    start: np.ndarray,
    config: FederatedConfig,
    seed: int,
    on_round: Callable[[int, np.ndarray], None] | None = None,
) -> TrainingResult:
    """Federated averaging (McMahan et al., 2017), weighted by patients.

    Trusts send patients x change and patients, both inside the secure sum, so the server learns
    neither a trust's model nor its size.
    """
    params = start.copy()
    weather = np.random.default_rng([seed, 999])
    rngs = [np.random.default_rng([seed, index]) for index in range(len(sites))]
    threshold = threshold_for(len(sites))
    skipped = sent = 0
    for number in range(config.rounds):
        vectors = {}
        for index, site in enumerate(sites):
            change = site.local_update(model, params, config, rngs[index]) - params
            vectors[index] = np.append(change * len(site.y), len(site.y))
        online = _online(len(sites), config.participation, weather)
        try:
            total, size = add_up(vectors, online, threshold, config.secure)
        except AggregationError as error:
            skipped += 1
            log.warning("round %d skipped: %s", number, error)
            continue
        sent += size
        params = params + total[:-1] / total[-1]
        if on_round:
            on_round(number, params)
    return TrainingResult(params, config.rounds, skipped, bytes_per_trust=sent)


def train_private(
    sites: list[Site],
    model: Network,
    start: np.ndarray,
    config: PrivacyConfig,
    seed: int,
    participation: float = 1.0,
    secure: bool = False,
) -> TrainingResult:
    """Federated DP-SGD. Each trust adds a slice of the noise, and only the sum is ever visible, so
    the full protection holds against the server as well as anyone who later has the model."""
    if len(sites) < config.min_trusts:
        raise ValueError(f"needs at least {config.min_trusts} trusts to share the noise")
    if threshold_for(len(sites)) < config.min_trusts:
        raise ValueError("a round could finish with too little noise: raise the threshold")
    noise = noise_for(config.epsilon, config.delta, config.sampling_rate, config.steps)
    expected = config.sampling_rate * sum(len(site.y) for site in sites)
    params, velocity = start.copy(), np.zeros(model.size)
    weather = np.random.default_rng([seed, 999])
    rngs = [np.random.default_rng([seed, 7, index]) for index in range(len(sites))]
    skipped = sent = 0
    for number in range(config.steps):
        vectors = {
            index: site.private_sum(model, params, config, noise, rngs[index])
            for index, site in enumerate(sites)
        }
        online = _online(len(sites), participation, weather)
        try:
            total, size = add_up(vectors, online, threshold_for(len(sites)), secure)
        except AggregationError:
            skipped += 1
            continue
        sent += size
        velocity = config.momentum * velocity + total / expected
        # The step shrinks to a tenth, which averages out noise near the end.
        rate = config.learning_rate * (1 - 0.9 * number / config.steps) * (1 - config.momentum)
        params = params - rate * velocity
    epsilon = epsilon_spent(config.sampling_rate, noise, config.steps, config.delta)
    return TrainingResult(params, config.steps, skipped, epsilon, noise, sent)


def train_alone(
    sites: list[Site],
    model: Network,
    start: np.ndarray,
    config: FederatedConfig,
    seed: int,
    check: tuple[np.ndarray, np.ndarray],
) -> np.ndarray:
    """Ordinary training on the given records, stopping at the round that validates best. Used for
    each trust by itself, and for the pooled model that privacy rules out."""
    pooled = Site("pooled", np.vstack([s.x for s in sites]), np.concatenate([s.y for s in sites]))
    rng = np.random.default_rng([seed, 31])
    params = best = start
    best_loss = float(np.mean(model.losses(start, *check)))
    for _ in range(config.rounds):
        params = pooled.local_update(model, params, config, rng)
        loss = float(np.mean(model.losses(params, *check)))
        if loss < best_loss:
            best, best_loss = params, loss
    return best
