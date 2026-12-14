import pytest

from service_charge_patch_agent.faults import get
from service_charge_patch_agent.sandbox import Sandbox


@pytest.fixture
def clean():
    box = Sandbox.create()
    yield box
    box.close()


@pytest.fixture
def broken():
    box = Sandbox.create(get("F01"))
    yield box
    box.close()
