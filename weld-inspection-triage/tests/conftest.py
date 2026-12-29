from __future__ import annotations

import numpy as np
import pytest

from weld_inspection_triage.config import DataSettings, Settings
from weld_inspection_triage.data import generate_welds
from weld_inspection_triage.pipeline import Prepared, prepare


@pytest.fixture(scope="session")
def small_settings() -> Settings:
    """A shop small enough to test in seconds but big enough to have defects in every split."""
    return Settings().with_welds(9_000)


@pytest.fixture(scope="session")
def welds(small_settings: Settings):
    return generate_welds(small_settings.data)


@pytest.fixture(scope="session")
def prepared(small_settings: Settings) -> Prepared:
    return prepare(small_settings)


@pytest.fixture(scope="session")
def prepared_medium() -> Prepared:
    """Big enough for the model to have something to learn: the small shop is not.

    A gradient-boosted model trained on nine thousand welds — around four hundred of them
    defective, split three ways — does no better than the shop's heat-input rule, which is a
    genuine finding and the reason the model-quality tests use this fixture instead.
    """
    return prepare(Settings().with_welds(40_000))


@pytest.fixture
def scores_and_labels() -> tuple[np.ndarray, np.ndarray]:
    """A ranking that is good but not perfect, with a 10% positive rate."""
    rng = np.random.default_rng(0)
    labels = (rng.random(4_000) < 0.10).astype(int)
    scores = np.clip(rng.normal(0.35, 0.18, size=labels.size) + 0.3 * labels, 0.0, 1.0)
    return scores, labels


@pytest.fixture
def tiny_data_settings() -> DataSettings:
    return DataSettings(welds=2_000, months=6, supplier_change_month=4)
