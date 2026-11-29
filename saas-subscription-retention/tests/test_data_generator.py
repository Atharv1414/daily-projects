from saas_retention.data_generator import generate, seat_price
from saas_retention.validation import validate


def test_generator_is_reproducible():
    a, b = generate(200, seed=1), generate(200, seed=1)
    assert a.accounts.equals(b.accounts)
    assert a.snapshots.equals(b.snapshots)


def test_generated_data_passes_validation(data):
    validate(data.accounts, data.snapshots)


def test_churned_accounts_stop_paying(data):
    churned = data.accounts.dropna(subset=["churn_month"]).set_index("account_id")["churn_month"]
    last = data.snapshots.groupby("account_id")["month"].max()
    assert (last[churned.index] < churned).all()


def test_starter_price_rise():
    import pandas as pd

    assert seat_price("Starter", pd.Period("2025-03", "M")) == 12.0
    assert seat_price("Starter", pd.Period("2025-04", "M")) == 14.0
    assert seat_price("Growth", pd.Period("2025-04", "M")) == 20.0
