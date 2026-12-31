import pandas as pd

from dealer_group_performance_bi.data_generator import YEAR_END, generate, list_price_on


def test_same_seed_gives_same_data(data):
    again = generate(seed=42)
    pd.testing.assert_frame_equal(data.vehicles, again.vehicles)
    pd.testing.assert_frame_equal(data.workshop_jobs, again.workshop_jobs)


def test_different_seed_gives_different_data(data):
    assert not data.vehicles["list_price"].equals(generate(seed=7).vehicles["list_price"])


def test_price_cut_policy_steps_at_45_60_75_90_days():
    assert list_price_on(10_000, 44) == 10_000
    assert list_price_on(10_000, 45) == 9_700
    assert list_price_on(10_000, 89) == round(10_000 * 0.97**3, 2)
    assert list_price_on(10_000, 200) == round(10_000 * 0.97**4, 2)


def test_unsold_vehicles_have_no_sale_fields(data):
    unsold = data.vehicles[data.vehicles["sold_date"].isna()]
    assert len(unsold) > 0
    assert unsold[["sale_price", "finance_commission", "addon_gross"]].isna().all().all()


def test_no_sale_after_year_end_or_before_stock_in(data):
    sold = data.vehicles.dropna(subset=["sold_date"])
    assert (pd.to_datetime(sold["sold_date"]) <= YEAR_END).all()
    assert (sold["sold_date"] >= sold["stock_in_date"]).all()
