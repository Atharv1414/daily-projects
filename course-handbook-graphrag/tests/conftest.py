import pytest

from course_handbook_graphrag.bm25 import BM25
from course_handbook_graphrag.corpus import build_world
from course_handbook_graphrag.questions import build_questions


@pytest.fixture(scope="session")
def world():
    return build_world(2026)


@pytest.fixture(scope="session")
def questions(world):
    return build_questions(world)


@pytest.fixture(scope="session")
def index(world):
    return BM25(world.passages)


@pytest.fixture(scope="session")
def programmes(world):
    return [g.name for g in world.programmes.values()]
