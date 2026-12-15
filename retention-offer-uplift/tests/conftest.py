import pytest

from retention_uplift.cleaning import clean
from retention_uplift.config import Settings
from retention_uplift.generator import generate_pilot
from retention_uplift.pipeline import run


@pytest.fixture(scope="session")
def pilot():
    return generate_pilot(20_000, seed=7)


@pytest.fixture(scope="session")
def table(pilot):
    return clean(pilot.raw)[0]


@pytest.fixture(scope="session")
def study():
    return run(Settings(customers=12_000, seed=3, folds=2, bootstrap_rounds=40))
