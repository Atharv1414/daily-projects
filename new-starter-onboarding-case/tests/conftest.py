import pytest

from new_starter_onboarding_case import cleaning, mining
from new_starter_onboarding_case.config import Settings
from new_starter_onboarding_case.datagen import generate
from new_starter_onboarding_case.pipeline import run


@pytest.fixture(scope="session")
def small():
    """A smaller seeded world for fast tests."""
    raw, hires = generate(Settings(hires=900))
    log, clog = cleaning.clean_log(raw)
    cases = mining.case_table(log, cleaning.clean_hires(hires))
    return {"raw": raw, "hires": hires, "log": log, "clog": clog, "cases": cases}


@pytest.fixture(scope="session")
def results():
    return run(draws=300)
