"""Attacks on our own system. A privacy claim nobody has tried to break isn't worth much."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .evaluation import auroc
from .model import Network


@dataclass(frozen=True)
class Reconstruction:
    record: np.ndarray
    readmitted: bool


def reconstruct_patient(model: Network, gradient: np.ndarray) -> Reconstruction:
    """Reads a patient's record out of the gradient they produced alone.

    A hidden unit's weight gradient is (its error) x (the inputs) and its bias gradient is the
    error, so one divided by the other *is* the record. The sign of the last entry is the outcome.
    """
    weights, biases, _, last = model.split(gradient)
    usable = np.abs(biases) > 1e-12
    if not usable.any():
        return Reconstruction(np.zeros(model.inputs), last < 0)
    # Weighted by the bias gradient's size, which is least squares over all hidden units.
    record = weights[:, usable] @ biases[usable] / np.sum(biases[usable] ** 2)
    return Reconstruction(record, last < 0)


def similarity(record: np.ndarray, guess: np.ndarray) -> float:
    """Correlation between the true record and the attacker's version."""
    if np.std(guess) == 0 or np.std(record) == 0:
        return 0.0
    return float(np.corrcoef(record, guess)[0, 1])


@dataclass(frozen=True)
class MembershipResult:
    auc: float
    """0.5 means the attacker is guessing."""
    caught_at_1_percent: float
    """Members identified while wrongly accusing 1% of non-members."""


def membership_attack(
    model: Network,
    params: np.ndarray,
    reference: np.ndarray,
    members: tuple[np.ndarray, np.ndarray],
    others: tuple[np.ndarray, np.ndarray],
) -> MembershipResult:
    """Guesses who was in the training data: people the model fits suspiciously well.

    Some patients are easy for any model, so each loss is compared with the loss under a reference
    model the attacker trained on other people (Watson et al., 2022).
    """

    def suspicion(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return model.losses(reference, x, y) - model.losses(params, x, y)

    inside, outside = suspicion(*members), suspicion(*others)
    truth = np.concatenate([np.ones(len(inside)), np.zeros(len(outside))])
    bar = np.quantile(outside, 0.99)
    return MembershipResult(
        auroc(truth, np.concatenate([inside, outside])), float(np.mean(inside > bar))
    )
