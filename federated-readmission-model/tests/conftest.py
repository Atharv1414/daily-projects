from __future__ import annotations

import numpy as np
import pytest

from federated_readmission.config import DataConfig, ExperimentConfig, ModelConfig
from federated_readmission.data import make_network
from federated_readmission.features import FEATURE_NAMES
from federated_readmission.federated import Site
from federated_readmission.model import Network


@pytest.fixture(scope="session")
def config() -> ExperimentConfig:
    return ExperimentConfig(data=DataConfig(seed=5, scale=0.15), model=ModelConfig(hidden=8))


@pytest.fixture(scope="session")
def network(config):
    return make_network(config.data)


@pytest.fixture(scope="session")
def sites(network):
    return [Site.from_trust(trust) for trust in network.members]


@pytest.fixture(scope="session")
def model() -> Network:
    return Network(len(FEATURE_NAMES), 8)


@pytest.fixture(scope="session")
def start(model):
    return model.initial(ModelConfig(hidden=8))


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(0)
