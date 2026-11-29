import pandas as pd
import pytest

from saas_retention.data_generator import generate


@pytest.fixture(scope="session")
def data():
    return generate(n_accounts=600, seed=7)


def snap(rows):
    """Build a snapshot table from (account, 'YYYY-MM', mrr) tuples."""
    return pd.DataFrame(
        [
            {"account_id": a, "month": pd.Timestamp(m + "-01"), "plan": "Starter", "seats": 1, "mrr": v}
            for a, m, v in rows
        ]
    )
