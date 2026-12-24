import pandas as pd

from pharma_sales_bi.data_generator import BRAND, REGIONS, SEGMENT_MIX, generate


def test_generation_is_reproducible(data):
    again = generate(seed=42)
    pd.testing.assert_frame_equal(data.sales, again.sales)
    pd.testing.assert_frame_equal(data.patients, again.patients)


def test_different_seed_gives_different_data(data):
    assert not data.sales["units"].equals(generate(seed=7).sales["units"])


def test_grain_and_sizes(data):
    n_accounts = len(REGIONS) * len(SEGMENT_MIX)
    assert len(data.accounts) == n_accounts
    assert len(data.sales) == n_accounts * len(data.months)
    assert not data.sales.duplicated(["month_key", "account_key"]).any()
    assert data.accounts["account_name"].is_unique


def test_patient_flow_is_consistent(data):
    p = data.patients.sort_values(["account_key", "month_key"])
    assert (p["active_patients"] <= p["eligible_patients"]).all()
    assert (p[["new_starts", "stops", "active_patients"]] >= 0).all().all()


def test_own_units_never_exceed_class(data):
    m = data.market_units.groupby(["month_key", "account_key"])["units"].sum().rename("cls")
    own = data.sales.set_index(["month_key", "account_key"])["units"]
    assert (own.sort_index().to_numpy() <= m.sort_index().to_numpy()).all()


def test_targets_only_for_budget_year(data):
    assert set(data.targets["month_key"] // 100) == {2026}
    assert data.products.loc[data.products["is_own_brand"], "product_name"].tolist() == [BRAND]
