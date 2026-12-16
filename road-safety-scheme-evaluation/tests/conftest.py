from pathlib import Path

import pandas as pd
import pytest

from road_safety_scheme_evaluation.clean import Clean, load
from road_safety_scheme_evaluation.config import World
from road_safety_scheme_evaluation.generate import Truth, generate
from road_safety_scheme_evaluation.report import Analysis, analyse

SMALL = World(seed=5, sites=900, treated_per_wave=30, noise_collisions=1_500)


@pytest.fixture(scope="session")
def raw(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Truth]:
    folder = tmp_path_factory.mktemp("county") / "raw"
    return folder, generate(SMALL, folder)


@pytest.fixture(scope="session")
def data(raw: tuple[Path, Truth]) -> Clean:
    return load(raw[0])


@pytest.fixture(scope="session")
def analysis(raw: tuple[Path, Truth]) -> Analysis:
    return analyse(raw[0])


@pytest.fixture
def reports() -> pd.DataFrame:
    """Three collision reports, the first sent twice."""
    return pd.DataFrame(
        {
            "collision_ref": ["a", "b", "a", "c"],
            "date": ["2018-03-05", "05/03/2018", "", "2019-01-01"],
            "easting": [410_000.0, 260_000.0, 410_000.0, None],
            "northing": [260_000.0, 410_000.0, 260_000.0, 260_000.0],
            "severity": ["Slight", "SERIOUS ", "Serious", "Slight"],
            "received_at": ["2018-03-10", "2018-03-11", "2018-04-01", "2019-01-09"],
        }
    )


@pytest.fixture
def casualties() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "collision_ref": ["a", "b", "b", "c"],
            "casualty_severity": ["Serious", "Slight", "Fatal", "Slight"],
        }
    )
