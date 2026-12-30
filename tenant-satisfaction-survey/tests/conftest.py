from types import SimpleNamespace

import pytest

from tenant_satisfaction_survey.change import analyse
from tenant_satisfaction_survey.clean import load
from tenant_satisfaction_survey.messy import export
from tenant_satisfaction_survey.world import build


@pytest.fixture(scope="session")
def survey(tmp_path_factory):
    """The whole exercise, once: the world, its messy files, the cleaned data and the answer."""
    folder = tmp_path_factory.mktemp("data")
    world = build()
    planted = export(world, folder)
    data = load(folder)
    return SimpleNamespace(
        world=world, folder=folder, planted=planted, data=data, result=analyse(data)
    )
