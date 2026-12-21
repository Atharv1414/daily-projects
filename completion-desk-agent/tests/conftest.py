import pytest

from completion_desk_agent.gateway import Gateway
from completion_desk_agent.interpreter import Interpreter
from completion_desk_agent.labels import Labelled
from completion_desk_agent.office import make_office

REF = "PM-0001"


@pytest.fixture
def office():
    return make_office(3, seed=5)


@pytest.fixture
def desk(office):
    """Runs a plan against the office. The reader gives back whatever `answers` says."""

    class Desk:
        def __init__(self):
            self.office = office
            self.case = office.cases[REF]
            self.asked = []
            self.answers = {}
            self.gateway = Gateway(office, self.approve)

        def approve(self, request):
            self.asked.append(request)
            return not request.warnings

        def run(self, plan):
            interpreter = Interpreter(
                self.gateway, lambda text, question, kind: Labelled(self.answers[kind])
            )
            interpreter.run(plan)
            return interpreter.names

        @property
        def did(self):
            return [e.tool for e in office.effects]

    return Desk()
