from __future__ import annotations

import pytest

from motor_insurance_pricing.cleaning import build_modelling_data
from motor_insurance_pricing.config import Settings
from motor_insurance_pricing.features import add_rating_factors, temporal_split
from motor_insurance_pricing.generator import generate_book
from motor_insurance_pricing.pipeline import LOSS, run_study


@pytest.fixture(scope="session")
def small_settings() -> Settings:
    return Settings(policies_per_year=12_000, bootstrap_samples=20, seed=11)


@pytest.fixture(scope="session")
def book(small_settings):
    return generate_book(small_settings)


@pytest.fixture(scope="session")
def modelling(book, small_settings):
    return build_modelling_data(book.policies, book.claims, small_settings)


@pytest.fixture(scope="session")
def split(modelling, small_settings):
    frame = add_rating_factors(modelling.frame)
    frame[LOSS] = frame["incurred_capped"] + modelling.large_loss_loading * frame["exposure"]
    return temporal_split(frame, small_settings)


@pytest.fixture(scope="session")
def study(small_settings):
    return run_study(small_settings)
