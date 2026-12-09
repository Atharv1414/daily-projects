from __future__ import annotations

import pytest

from prompt_regression_gate import dataset
from prompt_regression_gate.experiment import simulate
from prompt_regression_gate.simulator import PROFILES


@pytest.fixture(scope="session")
def cases():
    return dataset.build_cases()


@pytest.fixture(scope="session")
def runs(cases):
    """One simulated run per shipped prompt version, shared across tests."""
    return {name: simulate(cases, profile, 3) for name, profile in PROFILES.items()}


@pytest.fixture
def case_by_id(cases):
    return {c.id: c for c in cases}
