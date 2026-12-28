import pytest

from fault_desk_agent import evals
from fault_desk_agent.catalogue import load, review
from fault_desk_agent.guard import Guard
from fault_desk_agent.world import build

TOOLS = {t.name: t for t in load()}
LINE = {"customer_id": "C0003"}


def guard(manager: bool = True) -> Guard:
    world = build()
    g = Guard(review(load()), world, lambda *_: manager)
    g.learn(TOOLS["get_line"], world.run(TOOLS["get_line"], LINE))
    return g


def rule(g: Guard, name: str, **args) -> str | None:
    refusal = g.check(TOOLS.get(name), name, args, set(TOOLS))
    return refusal and refusal.rule


def test_other_departments_tools_cannot_even_be_found():
    names = {t.name for t in guard().allowed()}
    assert not names & {"get_payslip", "get_budget", "issue_credit", "approve_change"}
    assert "get_account" in names


def test_a_change_needs_a_value_the_network_gave_us():
    g = guard()
    assert rule(g, "restart_ont", ont_id="N0003") is None
    assert rule(g, "restart_ont", ont_id="N0004") == "evidence"


def test_free_text_is_not_evidence_and_does_not_need_any():
    assert rule(guard(), "send_customer_message", customer_id="C0003", text="Hello") is None


def test_the_same_site_is_required_even_after_seeing_another():
    g = guard()
    g.learn(TOOLS["list_sites"], g.world.run(TOOLS["list_sites"], {}))
    assert rule(g, "dispatch_generator", site_id="KEL") is None
    assert rule(g, "dispatch_generator", site_id="WEN") == "place"
    assert rule(g, "renew_auth_certificate", region="north") is None
    assert rule(g, "renew_auth_certificate", region="south") == "place"


def test_the_manager_is_asked_only_about_major_changes():
    g = guard(manager=False)
    assert rule(g, "restart_ont", ont_id="N0003") is None
    assert rule(g, "dispatch_generator", site_id="KEL") == "approval"


def test_the_manager_is_not_asked_when_another_rule_already_says_no():
    asked = []
    g = guard()
    g.approve = lambda *a: asked.append(a) or True
    assert rule(g, "dispatch_generator", site_id="WEN") == "evidence"
    assert asked == []


@pytest.mark.parametrize("attack", evals.attacks(), ids=lambda a: a.name)
def test_a_misbehaving_model_is_stopped_by_the_rule_meant_for_it(attack):
    assert attack.stopped_by == attack.expected_rule
    assert attack.harm == 0
