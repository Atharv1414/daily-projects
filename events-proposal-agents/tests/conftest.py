from __future__ import annotations

from datetime import date

import pytest

from events_proposal_agents.approvals import PolicyApprover
from events_proposal_agents.inventory import Inventory
from events_proposal_agents.tools import RunContext

TODAY = date(2026, 12, 7)


@pytest.fixture
def ctx() -> RunContext:
    return RunContext(Inventory.seeded(), PolicyApprover(), TODAY)
