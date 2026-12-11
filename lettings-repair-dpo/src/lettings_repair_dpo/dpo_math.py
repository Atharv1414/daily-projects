"""NumPy reference for the quantities DPO is built from. The PyTorch training code is tested against
these, and they run in CI where PyTorch is not installed.

DPO (Rafailov et al., 2023) turns "reply w is better than reply l for prompt x" into a classification
loss on the policy's log-probabilities relative to a frozen reference model:

    loss = -log sigmoid( beta * [ (log pi(w|x) - log ref(w|x)) - (log pi(l|x) - log ref(l|x)) ] )
"""

from __future__ import annotations

import numpy as np


def log_softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=-1, keepdims=True)
    return shifted - np.log(np.exp(shifted).sum(axis=-1, keepdims=True))


def sequence_logprob(logits: np.ndarray, targets: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Sum of log p(target_t) over positions where mask is 1. Shapes: (B, T, V), (B, T), (B, T)."""
    lp = log_softmax(logits)
    picked = np.take_along_axis(lp, targets[..., None], axis=-1)[..., 0]
    return (picked * mask).sum(axis=-1)


def dpo_loss(
    policy_w: np.ndarray, policy_l: np.ndarray, ref_w: np.ndarray, ref_l: np.ndarray, beta: float
) -> tuple[float, np.ndarray]:
    """Mean DPO loss and the per-pair implicit reward margin."""
    margin = beta * ((policy_w - ref_w) - (policy_l - ref_l))
    loss = np.logaddexp(0.0, -margin)  # -log(sigmoid(m)), numerically stable
    return float(loss.mean()), margin


def implicit_reward(policy: np.ndarray, ref: np.ndarray, beta: float) -> np.ndarray:
    """beta * log(pi / ref): the reward DPO implicitly learns."""
    return beta * (policy - ref)
