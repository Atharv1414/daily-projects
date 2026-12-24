import pytest

from energy_failure_demand_case import pipeline


@pytest.fixture(scope="session")
def results():
    """The whole analysis, run once with fewer simulations."""
    return pipeline.run(draws=1500)
