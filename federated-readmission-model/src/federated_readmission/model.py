"""A small neural network on a flat parameter vector, with gradients for each patient separately.

Differential privacy needs every patient's own gradient, so it can be cut down to size before
anything is added up. For one hidden layer that costs no more than an ordinary gradient.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import ModelConfig


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 0.5 * (1 + np.tanh(0.5 * x))


@dataclass(frozen=True)
class Network:
    """Shape only. Parameters are passed in, which keeps federated code to vector arithmetic.

    Layout: hidden weights (inputs x hidden), hidden biases, output weights, output bias.
    """

    inputs: int
    hidden: int

    @property
    def size(self) -> int:
        return self.inputs * self.hidden + 2 * self.hidden + 1

    def initial(self, config: ModelConfig) -> np.ndarray:
        rng = np.random.default_rng(config.seed)
        params = np.zeros(self.size)
        weights = rng.normal(0, np.sqrt(1 / self.inputs), (self.inputs, self.hidden))
        params[: weights.size] = weights.ravel()
        params[-1] = -1.8  # about one patient in seven comes back
        return params

    def split(self, params: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
        if params.shape != (self.size,):
            raise ValueError(f"expected {self.size} parameters, got {params.shape}")
        cut = self.inputs * self.hidden
        weights = params[:cut].reshape(self.inputs, self.hidden)
        biases = params[cut : cut + self.hidden]
        return weights, biases, params[cut + self.hidden : -1], float(params[-1])

    def logits(self, params: np.ndarray, x: np.ndarray) -> np.ndarray:
        weights, biases, out, bias = self.split(params)
        return np.tanh(x @ weights + biases) @ out + bias

    def predict(self, params: np.ndarray, x: np.ndarray) -> np.ndarray:
        return sigmoid(self.logits(params, x))

    def losses(self, params: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Log loss of each patient."""
        logits = self.logits(params, x)
        return np.logaddexp(0, logits) - y * logits

    def _backward(
        self, params: np.ndarray, x: np.ndarray, y: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        weights, biases, out, bias = self.split(params)
        active = np.tanh(x @ weights + biases)
        error = sigmoid(active @ out + bias) - y
        return active, error, error[:, None] * out * (1 - active**2)

    def gradient(self, params: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Mean gradient over the batch."""
        active, error, delta = self._backward(params, x, y)
        total = np.concatenate(
            [(x.T @ delta).ravel(), delta.sum(0), active.T @ error, [error.sum()]]
        )
        return total / len(y)

    def patient_gradients(self, params: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """One row for each patient. Large: used by tests and the reconstruction attack."""
        active, error, delta = self._backward(params, x, y)
        first = (x[:, :, None] * delta[:, None, :]).reshape(len(y), -1)
        return np.hstack([first, delta, active * error[:, None], error[:, None]])

    def clipped_sum(
        self, params: np.ndarray, x: np.ndarray, y: np.ndarray, clip: float
    ) -> np.ndarray:
        """Sum of patient gradients, each scaled down to length `clip` if longer.

        A hidden-layer gradient is an outer product, whose length is the product of the two
        lengths. So the clipping factors are found without building any patient's gradient.
        """
        if len(y) == 0:
            return np.zeros(self.size)
        active, error, delta = self._backward(params, x, y)
        squared = (np.sum(x**2, 1) + 1) * np.sum(delta**2, 1)
        squared += (np.sum(active**2, 1) + 1) * error**2
        factor = np.minimum(1, clip / np.maximum(np.sqrt(squared), 1e-12))
        delta = delta * factor[:, None]
        error = error * factor
        return np.concatenate(
            [(x.T @ delta).ravel(), delta.sum(0), active.T @ error, [error.sum()]]
        )
