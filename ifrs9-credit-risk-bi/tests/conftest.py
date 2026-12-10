import pytest

from ifrs9_credit_risk_bi.generator import generate
from ifrs9_credit_risk_bi.validation import run_checks
from ifrs9_credit_risk_bi.warehouse import build


@pytest.fixture(scope="session")
def extracts():
    """A bank a seventh of the usual size, with every kind of mess in it."""
    return generate(seed=3, opening=3000, monthly=70)


@pytest.fixture(scope="session")
def con(extracts):
    return build(extracts)


@pytest.fixture(scope="session")
def checks(con, extracts):
    return run_checks(con, extracts)


def one(con, sql, *values):
    return con.execute(sql, list(values)).fetchone()[0]
