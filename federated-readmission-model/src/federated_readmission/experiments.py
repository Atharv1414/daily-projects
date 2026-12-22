"""The comparisons in the README. Every method gets the same data, network shape and start."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import pandas as pd

from .attacks import membership_attack, reconstruct_patient, similarity
from .config import ExperimentConfig, FederatedConfig
from .data import Network as TrustNetwork
from .data import Trust, make_network
from .evaluation import auroc, calibration_error, capture_rate, fit_recalibration
from .features import FEATURE_NAMES, lace_style_score, to_labels, to_matrix
from .federated import Site, TrainingResult, train_alone, train_federated, train_private
from .model import Network, sigmoid
from .secure_aggregation import decode, encode, secure_sum

EPSILONS = (0.1, 0.3, 1.0, 3.0)
LACE, ALONE, FEDERATED, POOLED = "Points score", "Each trust alone", "Federated", "Pooled records"


def private_name(epsilon: float) -> str:
    return f"Private, epsilon {epsilon:g}"


@dataclass(frozen=True)
class Trained:
    network: TrustNetwork
    model: Network
    start: np.ndarray
    federated: TrainingResult
    private: dict[float, TrainingResult]
    alone: dict[str, np.ndarray]
    pooled: np.ndarray


def _validation(trusts: Sequence[Trust]) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.vstack([to_matrix(t.validation) for t in trusts]),
        np.concatenate([to_labels(t.validation) for t in trusts]),
    )


def train_everything(config: ExperimentConfig, epsilons: Sequence[float] = EPSILONS) -> Trained:
    network = make_network(config.data)
    sites = [Site.from_trust(trust) for trust in network.members]
    model = Network(len(FEATURE_NAMES), config.model.hidden)
    start = model.initial(config.model)
    seed = config.data.seed
    return Trained(
        network,
        model,
        start,
        train_federated(sites, model, start, config.federated, seed),
        {
            epsilon: train_private(
                sites, model, start, replace(config.privacy, epsilon=epsilon), seed
            )
            for epsilon in epsilons
        },
        {
            trust.name: train_alone(
                [site], model, start, config.federated, seed, _validation([trust])
            )
            for trust, site in zip(network.members, sites, strict=True)
        },
        train_alone(sites, model, start, config.federated, seed, _validation(network.members)),
    )


def score_trust(trained: Trained, trust: Trust) -> pd.DataFrame:
    """One row for each method, on this trust's latest discharges."""
    x, y = to_matrix(trust.test), to_labels(trust.test)
    shared = {FEDERATED: trained.federated.params, POOLED: trained.pooled}
    shared |= {private_name(e): result.params for e, result in trained.private.items()}
    if trust.name in trained.alone:
        shared[ALONE] = trained.alone[trust.name]

    rows = []
    points = lace_style_score(trust.test)
    rows.append({"method": LACE, "auroc": auroc(y, points), "capture": capture_rate(y, points)})
    held_x, held_y = _validation([trust])
    for method, params in shared.items():
        logits = trained.model.logits(params, x)
        slope, intercept = fit_recalibration(held_y, trained.model.logits(params, held_x))
        rows.append(
            {
                "method": method,
                "auroc": auroc(y, logits),
                "capture": capture_rate(y, logits),
                "calibration_error": calibration_error(y, sigmoid(logits)),
                "calibration_error_adjusted": calibration_error(
                    y, sigmoid(slope * logits + intercept)
                ),
            }
        )
    frame = pd.DataFrame(rows)
    return frame.assign(trust=trust.name, patients=len(y), trained_on=len(trust.train))


def run_seed(config: ExperimentConfig) -> pd.DataFrame:
    trained = train_everything(config)
    parts = [score_trust(trained, t).assign(member=True) for t in trained.network.members]
    parts += [score_trust(trained, t).assign(member=False) for t in trained.network.joiners]
    return pd.concat(parts, ignore_index=True).assign(seed=config.data.seed)


def _each_seed(
    work: Callable[[ExperimentConfig], Any],
    config: ExperimentConfig,
    seeds: Sequence[int],
    workers: int,
) -> list[Any]:
    configs = [replace(config, data=replace(config.data, seed=seed)) for seed in seeds]
    if workers == 1 or len(configs) == 1:
        return [work(one) for one in configs]
    # One thread each: the matrices are small, and threads would fight over the cores.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
        os.environ.setdefault(name, "1")
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(work, configs))


def run_seeds(config: ExperimentConfig, seeds: Sequence[int], workers: int = 4) -> pd.DataFrame:
    return pd.concat(_each_seed(run_seed, config, seeds, workers), ignore_index=True)


def summarise(results: pd.DataFrame) -> pd.DataFrame:
    """Average over trusts (every trust counts once), then mean and spread over seeds."""
    measures = ["auroc", "capture", "calibration_error", "calibration_error_adjusted"]
    by_seed = results.groupby(["member", "method", "seed"])[measures].mean()
    grouped = by_seed.groupby(["member", "method"])
    table = grouped.mean()
    table["auroc_sd"] = grouped["auroc"].std(ddof=1)
    return table.reset_index().sort_values(["member", "auroc"], ascending=[False, True])


def gains_by_size(results: pd.DataFrame) -> pd.DataFrame:
    """What joining is worth to each trust: federated minus alone."""
    members = results[results["member"]]
    wide = members.pivot_table(index=["trust", "seed"], columns="method", values="auroc")
    gain = (wide[FEDERATED] - wide[ALONE]).groupby("trust")
    sizes = members.groupby("trust")["trained_on"].first()
    table = pd.DataFrame(
        {
            "trained_on": sizes,
            "alone": wide[ALONE].groupby("trust").mean(),
            "federated": wide[FEDERATED].groupby("trust").mean(),
            "gain": gain.mean(),
            "seeds_better": gain.apply(lambda g: int((g > 0).sum())),
        }
    )
    return table.sort_values("trained_on").reset_index()


@dataclass(frozen=True)
class AttackReport:
    exact: float
    """Similarity of the record rebuilt from a bare gradient, averaged over patients."""
    outcomes_read: float
    masked: float
    noisy: float
    membership: pd.DataFrame


def run_attacks(trained: Trained, config: ExperimentConfig, patients: int = 200) -> AttackReport:
    """Plays a curious server, then someone who has only the finished model."""
    sites = [Site.from_trust(trust) for trust in trained.network.members]
    victim = min(sites, key=lambda site: len(site.y))
    rng = np.random.default_rng(config.data.seed)
    x, y = victim.x[:patients], victim.y[:patients]
    gradients = trained.model.patient_gradients(trained.federated.params, x, y)
    rebuilt = [reconstruct_patient(trained.model, g) for g in gradients]

    # The same upload through secure aggregation: the server holds only the masked version.
    masked = []
    for row in range(0, len(y), max(1, len(y) // 40)):
        everyone = {i: encode(np.zeros(trained.model.size), 5) for i in range(5)}
        everyone[0] = encode(gradients[row], 5)
        _, transcript = secure_sum(everyone, threshold=3)
        guess = reconstruct_patient(trained.model, decode(transcript.uploads[0]))
        masked.append(similarity(x[row], guess.record))

    # And from the published noisy sum, granting the attacker every other patient's gradient.
    private = trained.private[config.privacy.epsilon]
    clip = config.privacy.clip
    noise = float(private.noise or 0) * clip
    noisy = []
    for row, gradient in enumerate(gradients):
        clipped = gradient * min(1, clip / np.linalg.norm(gradient))
        seen = clipped + rng.normal(0, noise, trained.model.size)
        noisy.append(similarity(x[row], reconstruct_patient(trained.model, seen).record))

    return AttackReport(
        float(np.mean([similarity(a, b.record) for a, b in zip(x, rebuilt, strict=True)])),
        float(np.mean([b.readmitted == bool(t) for b, t in zip(rebuilt, y, strict=True)])),
        float(np.mean(masked)),
        float(np.mean(noisy)),
        _membership(trained, config, victim),
    )


def attack_seed(config: ExperimentConfig) -> AttackReport:
    return run_attacks(train_everything(config, (config.privacy.epsilon,)), config)


def attack_seeds(config: ExperimentConfig, seeds: Sequence[int], workers: int = 4) -> AttackReport:
    """Averages over networks: one small trust alone is too few patients to judge by."""
    reports = _each_seed(attack_seed, config, seeds, workers)
    membership = pd.concat([r.membership for r in reports]).groupby("model", sort=False).mean()
    parts = ("exact", "outcomes_read", "masked", "noisy")
    means = (float(np.mean([getattr(r, part) for r in reports])) for part in parts)
    return AttackReport(*means, membership.reset_index())


def _membership(trained: Trained, config: ExperimentConfig, victim: Site) -> pd.DataFrame:
    """Against the smallest trust, whose few patients are the easiest to memorise."""
    trust = next(t for t in trained.network.members if t.name == victim.name)
    outsiders = (to_matrix(trust.test), to_labels(trust.test))
    # A careless trust: its own model, trained far too long with nothing to stop it.
    careless = FederatedConfig(rounds=400, batch_size=16, learning_rate=0.1, weight_decay=0)
    params = trained.start
    rng = np.random.default_rng(config.data.seed)
    for _ in range(careless.rounds):
        params = victim.local_update(trained.model, params, careless, rng)
    # The attacker's own data: the trusts that never joined.
    outside = [Site.from_trust(t) for t in trained.network.joiners]
    reference = train_alone(
        outside,
        trained.model,
        trained.start,
        config.federated,
        config.data.seed,
        _validation(trained.network.joiners),
    )
    targets = {
        "Careless local model": params,
        ALONE: trained.alone[victim.name],
        FEDERATED: trained.federated.params,
        private_name(config.privacy.epsilon): trained.private[config.privacy.epsilon].params,
    }
    rows = []
    for name, weights in targets.items():
        result = membership_attack(
            trained.model, weights, reference, (victim.x, victim.y), outsiders
        )
        rows.append(
            {"model": name, "auc": result.auc, "caught_at_1_percent": result.caught_at_1_percent}
        )
    return pd.DataFrame(rows)
