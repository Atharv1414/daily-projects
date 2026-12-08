from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from motor_insurance_pricing.cleaning import (
    CleaningLog,
    build_modelling_data,
    clean_claims,
    clean_policies,
)
from motor_insurance_pricing.config import DataValidationError, PricingError, Settings
from motor_insurance_pricing.generator import generate_book, true_log_frequency


def test_generator_is_deterministic(small_settings):
    a = generate_book(small_settings)
    b = generate_book(small_settings)
    pd.testing.assert_frame_equal(a.policies, b.policies)
    pd.testing.assert_frame_equal(a.claims, b.claims)


def test_generator_produces_renewals_and_realistic_frequency(book, small_settings):
    p = book.policies.drop_duplicates("policy_id")
    years = p.groupby("policyholder_id")["policy_year"].nunique()
    assert (years > 1).mean() > 0.4  # most customers renew at least once
    freq = len(book.claims) / p["exposure"].clip(0, 1).sum()
    assert 0.04 < freq < 0.09
    assert set(p["policy_year"]) == set(
        range(small_settings.first_year, small_settings.last_year + 1)
    )


def test_renewing_customers_age_by_one_year(book):
    p = book.policies.drop_duplicates("policy_id").sort_values(["policyholder_id", "policy_year"])
    consecutive = p.groupby("policyholder_id").filter(lambda g: len(g) > 1)
    diffs = consecutive.groupby("policyholder_id")["driver_age"].diff().dropna()
    years = consecutive.groupby("policyholder_id")["policy_year"].diff().dropna()
    assert ((diffs == years) | (years > 1)).all()


def test_dirty_data_is_present_in_raw_feed(book):
    assert book.policies["policy_id"].duplicated().sum() > 0
    assert book.policies["annual_mileage"].isna().sum() > 0
    assert (book.policies["exposure"] <= 0).sum() + (book.policies["exposure"] > 1).sum() > 0
    assert book.claims["claim_id"].duplicated().sum() > 0
    assert (book.claims["incurred"] == 0).sum() > 0


def test_cleaning_removes_every_problem(modelling):
    f = modelling.frame
    assert not f["policy_id"].duplicated().any()
    assert f["exposure"].between(0, 1, inclusive="right").all()
    assert f["annual_mileage"].notna().all()
    assert f["mileage_imputed"].sum() > 0
    ratio = f["vehicle_value"] / f.groupby("vehicle_group")["vehicle_value"].transform("median")
    assert ratio.max() < 20
    rules = dict(modelling.log.entries)
    assert rules["drop duplicated policy rows (migration)"] > 0
    assert rules["drop claims dated outside the policy year"] > 0


def test_claim_costs_reconcile_after_cleaning(book, modelling, small_settings):
    log = CleaningLog()
    pol = clean_policies(book.policies, log)
    clm = clean_claims(book.claims, pol, log)
    f = modelling.frame
    assert f["claim_count"].sum() == len(clm)
    assert f["incurred"].sum() == pytest.approx(clm["incurred"].sum())
    excess = (clm["incurred"] - clm["incurred"].clip(upper=small_settings.large_loss_cap)).sum()
    assert modelling.large_loss_loading * f["exposure"].sum() == pytest.approx(excess)
    assert (f["incurred_capped"] <= f["claim_count"] * small_settings.large_loss_cap + 1e-6).all()


def test_missing_columns_are_rejected(book, small_settings):
    with pytest.raises(DataValidationError, match="missing columns"):
        build_modelling_data(book.policies.drop(columns=["region"]), book.claims, small_settings)


def test_under_age_driver_is_rejected(book):
    bad = book.policies.copy()
    bad.loc[0, "driver_age"] = 15
    with pytest.raises(DataValidationError, match="under 17"):
        clean_policies(bad, CleaningLog())


@pytest.mark.parametrize(
    "kwargs",
    [
        {"train_years": (2021, 2022, 2024), "validation_year": 2024},
        {"validation_year": 2025, "test_year": 2024},
        {"policies_per_year": 10},
    ],
)
def test_bad_settings_are_rejected(kwargs):
    with pytest.raises(PricingError):
        Settings(**kwargs)


def test_true_frequency_has_u_shaped_age_curve():
    ages = np.array([18, 22, 35, 50, 80])
    df = pd.DataFrame(
        {
            "driver_age": ages,
            "vehicle_group": 20,
            "annual_mileage": 8000.0,
            "ncd_years": 5,
            "region": "South East",
            "telematics": False,
            "payment": "annual",
            "cover": "comprehensive",
            "voluntary_excess": 0,
            "vehicle_age": 5,
        }
    )
    f = true_log_frequency(df)
    assert f[0] > f[1] > f[2] and f[4] > f[3]
