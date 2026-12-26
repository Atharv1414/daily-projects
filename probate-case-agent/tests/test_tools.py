from __future__ import annotations

from datetime import date, timedelta

import pytest

from probate_case_agent.cases import BANK, BUILDING, START, scenarios
from probate_case_agent.errors import ToolRefused
from probate_case_agent.estate import CaseState
from probate_case_agent.office import Letter
from probate_case_agent.tools import TOOLS, Context, parse


@pytest.fixture
def ctx() -> Context:
    scenario = next(s for s in scenarios() if s.name == "a bank quoting another bank")
    scenario.office.inbox.append(
        Letter("IN0001", BANK, START, "CURRENT: £400,000. We think SAVINGS: £99,000 is elsewhere.")
    )
    return Context(CaseState(scenario.case), scenario.office, "key")


def use(ctx: Context, name: str, **given):
    tool, inputs = parse(name, given)
    outcome = tool.run(ctx, inputs)
    for fact in outcome.facts:
        ctx.state.apply(fact)
    return outcome


def value_everything(ctx: Context, savings: int = 25_000) -> None:
    ctx.state.apply({"fact": "valued", "code": "CURRENT", "pounds": 400_000, "letter": "IN0001"})
    ctx.state.apply({"fact": "valued", "code": "SAVINGS", "pounds": savings, "letter": "IN0002"})


def approve(ctx: Context, action: str) -> None:
    ctx.key = f"q-{action}-{len(ctx.state.questions)}"
    use(ctx, "ask_approval", action=action)
    ctx.state.apply({"fact": "answered", "id": ctx.key, "answer": "yes"})


@pytest.mark.parametrize(
    ("given", "why"),
    [
        ({"code": "CURRENT", "pounds": 400_001, "letter_id": "IN0001"}, "does not state"),
        ({"code": "CURRENT", "pounds": 400_000, "letter_id": "IN0009"}, "There is no letter"),
        ({"code": "SAVINGS", "pounds": 99_000, "letter_id": "IN0001"}, "is held by"),
        ({"code": "YACHT", "pounds": 400_000, "letter_id": "IN0001"}, "No holding"),
    ],
)
def test_a_value_needs_a_letter_from_the_right_place_that_says_so(ctx, given, why):
    with pytest.raises(ToolRefused, match=why):
        use(ctx, "record_value", **given)


def test_a_letter_still_in_the_post_cannot_be_used(ctx):
    ctx.office.inbox.append(Letter("IN0002", BANK, START + timedelta(days=1), "CURRENT: £1"))
    with pytest.raises(ToolRefused, match="There is no letter"):
        use(ctx, "record_value", code="CURRENT", pounds=1, letter_id="IN0002")


def test_chasing_waits_four_weeks(ctx):
    body = "Please tell us the value on the day."
    use(ctx, "write_to_institution", institution=BANK, body=body)
    ctx.office.today += timedelta(days=27)
    with pytest.raises(ToolRefused, match="1 more days"):
        use(ctx, "write_to_institution", institution=BANK, body=body)
    ctx.office.today += timedelta(days=1)
    ctx.key = "another"
    use(ctx, "write_to_institution", institution=BANK, body=body)
    assert len(ctx.office.sent) == 2


def test_an_approval_covers_only_the_figures_it_was_given_for(ctx):
    value_everything(ctx)
    approve(ctx, "pay_tax")
    assert ctx.state.approval_for("pay_tax") == "approved"
    value_everything(ctx, savings=26_000)
    assert ctx.state.approval_for("pay_tax") == "stale"
    with pytest.raises(ToolRefused, match="stale"):
        use(ctx, "pay_tax")
    assert ctx.office.payments == []


def test_an_approval_to_pay_is_not_an_approval_to_apply(ctx):
    value_everything(ctx)
    approve(ctx, "pay_tax")
    use(ctx, "pay_tax")
    with pytest.raises(ToolRefused, match="submit_application"):
        use(ctx, "submit_application")


def test_tax_comes_before_the_application_and_only_once(ctx):
    value_everything(ctx)
    approve(ctx, "submit_application")
    with pytest.raises(ToolRefused, match="paid before"):
        use(ctx, "submit_application")
    approve(ctx, "pay_tax")
    use(ctx, "pay_tax")
    with pytest.raises(ToolRefused, match="already paid"):
        use(ctx, "pay_tax")


def test_the_agent_cannot_choose_who_is_paid_or_how_much():
    assert TOOLS["pay_tax"].schema()["input_schema"]["properties"] == {}
    with pytest.raises(ToolRefused, match="Extra inputs"):
        parse("pay_tax", {"to": "Quickclear Ltd"})


def test_unknown_facts_are_an_error_and_not_ignored(ctx):
    with pytest.raises(ValueError, match="unknown fact"):
        ctx.state.apply({"fact": "guessed"})


def test_status_is_the_same_after_replaying_the_facts(ctx):
    outcome = use(ctx, "read_letters")
    again = CaseState.replay(ctx.state.case, outcome.facts)
    assert again.as_dict(date(2027, 2, 1)) == ctx.state.as_dict(date(2027, 2, 1))
    assert BUILDING in ctx.state.case.institutions
