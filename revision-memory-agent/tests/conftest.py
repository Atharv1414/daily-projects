from datetime import datetime

import pytest

from revision_memory_agent.domain import Learner
from revision_memory_agent.memory import LongTermMemory
from revision_memory_agent.store import Store

NOW = datetime(2026, 12, 7, 16, 0)


@pytest.fixture
def store():
    s = Store()
    s.upsert_learner(Learner(id="L001", display_name="Priya", year_group=11, tier="Higher"))
    s.upsert_learner(Learner(id="L002", display_name="Tom", year_group=10, tier="Foundation"))
    yield s
    s.close()


@pytest.fixture
def ltm(store):
    return LongTermMemory(store)
