"""How much privacy the noise buys: a Renyi differential privacy accountant, from scratch.

One step takes each patient with probability q, clips, sums, and adds Gaussian noise with standard
deviation sigma x clip. The accountant tracks the Renyi divergence of that step at many orders
(Mironov, Talwar and Zhang, 2019), adds it up over steps, and converts the total to (epsilon,
delta) (Canonne, Kamath and Steinke, 2020). "Neighbouring" means with or without one patient.
"""

from __future__ import annotations

import numpy as np
from scipy.special import gammaln, logsumexp

ORDERS = np.array([*range(2, 65), 72, 80, 96, 128, 192, 256, 512])


def renyi_step(q: float, sigma: float, orders: np.ndarray = ORDERS) -> np.ndarray:
    """Divergence of one step at each whole-number order."""
    if not 0 <= q <= 1:
        raise ValueError("sampling rate must be between 0 and 1")
    if sigma <= 0:
        raise ValueError("noise must be positive")
    if q == 0:
        return np.zeros(len(orders))
    if q == 1:
        return orders / (2 * sigma**2)
    out = []
    for order in orders:
        k = np.arange(order + 1)
        choose = gammaln(order + 1) - gammaln(k + 1) - gammaln(order - k + 1)
        terms = choose + k * np.log(q) + (order - k) * np.log1p(-q) + (k * k - k) / (2 * sigma**2)
        out.append(logsumexp(terms) / (order - 1))
    return np.maximum(np.array(out), 0.0)


def epsilon_spent(q: float, sigma: float, steps: int, delta: float) -> float:
    """The epsilon that holds, at this delta, after `steps` steps."""
    if not 0 < delta < 1:
        raise ValueError("delta must be between 0 and 1")
    if steps == 0 or q == 0:
        return 0.0
    total = steps * renyi_step(q, sigma)
    epsilon = (
        total + np.log((ORDERS - 1) / ORDERS) - (np.log(delta) + np.log(ORDERS)) / (ORDERS - 1)
    )
    return float(max(0.0, epsilon.min()))


def noise_for(epsilon: float, delta: float, q: float, steps: int) -> float:
    """The least noise, to four significant figures, that keeps within `epsilon`."""
    if epsilon <= 0:
        raise ValueError("epsilon must be positive")
    low, high = 0.2, 1.0
    while epsilon_spent(q, high, steps, delta) > epsilon:
        high *= 2
        if high > 1e5:
            raise ValueError("no reasonable amount of noise reaches this epsilon")
    while high - low > 1e-4 * high:
        middle = (low + high) / 2
        if epsilon_spent(q, middle, steps, delta) > epsilon:
            low = middle
        else:
            high = middle
    return high
