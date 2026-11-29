import pytest

from saas_retention.drivers import (
    account_months,
    churn_by_segment,
    price_rise_effect,
    two_proportion_ztest,
    wilson_interval,
)


def test_wilson_interval_known_value():
    lo, hi = wilson_interval(10, 100)
    assert lo == pytest.approx(0.0552, abs=1e-4) and hi == pytest.approx(0.1744, abs=1e-4)


def test_account_months_counts_each_churn_once(data):
    am = account_months(data.accounts, data.snapshots)
    churned_in_window = data.accounts["churn_month"].notna().sum()
    assert am["churned"].sum() == churned_in_window
    assert am.groupby("account_id")["churned"].sum().max() == 1


def test_segments_recover_built_in_drivers(data):
    am = account_months(data.accounts, data.snapshots)
    billing = churn_by_segment(am, "billing")
    assert billing.loc["Monthly", "monthly_churn"] > billing.loc["Annual", "monthly_churn"]
    assert billing.attrs["chi2_p_value"] < 0.001
    onboard = churn_by_segment(am, "onboarding_completed")
    assert onboard.loc[False, "monthly_churn"] > onboard.loc[True, "monthly_churn"]


def test_two_proportion_ztest():
    r = two_proportion_ztest(50, 1000, 80, 1000)
    assert r.z == pytest.approx(2.73, abs=0.01)
    assert r.p_value < 0.01
    assert two_proportion_ztest(5, 100, 5, 100).p_value == pytest.approx(1.0)


def test_price_rise_effect_direction(data):
    r = price_rise_effect(account_months(data.accounts, data.snapshots), "Starter", "2025-04")
    assert r.rate_after > r.rate_before
