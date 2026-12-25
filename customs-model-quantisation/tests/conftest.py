from pathlib import Path

import numpy as np
import pytest

from customs_model_quantisation import store
from customs_model_quantisation.model import Config, Model, layer_names
from customs_model_quantisation.vocab import LETTERS, SEQUENCE_LENGTH

ARTIFACTS = Path(__file__).resolve().parents[1] / "artifacts"


@pytest.fixture(scope="session")
def tiny() -> Model:
    """A model with random weights: useless answers, but every shape and path is real."""
    config = Config(layers=2, width=32, heads=2)
    rng = np.random.default_rng(0)
    d = config.width
    shapes = {"qkv": (3 * d, d), "proj": (d, d), "fc1": (4 * d, d), "fc2": (d, 4 * d)}
    weights = {
        "tok": rng.normal(0, 0.3, (len(LETTERS), d)),
        "pos": rng.normal(0, 0.1, (SEQUENCE_LENGTH, d)),
        "lnf.g": np.ones(d),
        "lnf.b": np.zeros(d),
    }
    for name in layer_names(config):
        weights[name] = rng.normal(0, 0.2, shapes[name.split(".")[1]])
    for i in range(config.layers):
        for norm in ("ln1", "ln2"):
            weights |= {f"b{i}.{norm}.g": np.ones(d), f"b{i}.{norm}.b": np.zeros(d)}
    return Model.from_weights(config, weights)


@pytest.fixture(scope="session")
def shipped() -> Model:
    return store.load(ARTIFACTS / "model-small.npz")
