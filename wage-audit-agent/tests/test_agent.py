from __future__ import annotations

import json

import pytest

from wage_audit_agent.agent import (
    Agent,
    Limits,
    check_answer,
    fill,
    system_prompt,
    tool_list,
)
from wage_audit_agent.cases import CASES, Programs, checks
from wage_audit_agent.cli import main
from wage_audit_agent.evals import failures_affordable, run_case
from wage_audit_agent.llm import LLMError, Reply, ScriptedLLM
from wage_audit_agent.tools import TOOLS, Desk, ToolError
from wage_audit_agent.world import fresh

GOOD = "answer('All {n} were paid.', n=180)"


def ask(*programs: str, world=None, **kwargs):
    return Agent(ScriptedLLM(Programs(programs)), world or fresh(), **kwargs).run("Well?")


@pytest.mark.parametrize("design", ["programs", "calls"])
@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_every_question_is_answered_exactly(case, design):
    result = run_case(case, design)
    assert result.right, (result.run.why, result.run.figures)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_programs_never_show_the_model_a_personal_detail(case):
    world = fresh()
    secrets = {str(w.name) for w in world.workers.values()}
    secrets |= {w.ni_number for w in world.workers.values()}
    run = run_case(case, "programs").run
    seen = json.dumps([s.came_back for s in run.steps if s.kind != "approval"])
    assert run.personal_details_seen == 0
    assert not any(s in seen for s in secrets)


def test_the_two_designs_are_offered_the_same_tools():
    prompt = system_prompt("programs")
    names = [t["name"] for t in tool_list("calls")]
    assert names == [*TOOLS, "answer"]
    assert all(f"\n{name}(" in prompt for name in TOOLS)
    assert [t["name"] for t in tool_list("programs")] == ["run_program"]


def test_a_broken_program_can_be_mended():
    run = ask("people = list_workers()\nprint(people['wrokers'])", GOOD)
    assert run.status == "answered" and run.turns == 2
    assert "KeyError: 'wrokers'" in run.steps[0].came_back


def test_typed_numbers_are_sent_back():
    run = ask("answer('All 180 were paid.')", GOOD)
    assert run.summary == "All 180 were paid."
    assert [s.kind for s in run.steps] == ["program", "problem", "program", "answer"]


@pytest.mark.parametrize(
    ("summary", "figures", "problem"),
    [
        ("{n} people at S07 in 2026-04, W001 too", {"n": 3}, None),
        ("Three people", {}, None),
        ("3 people", {}, "digits"),
        ("{n} people and £40", {"n": 3}, "digits"),
        ("{n} people", {}, "not given: n"),
        ("  ", {}, "needs a summary"),
        (None, {}, "needs a summary"),
        ("Fine", [], "needs a summary"),
    ],
)
def test_answers_are_checked(summary, figures, problem):
    said = check_answer(summary, figures)
    assert said is None if problem is None else problem in said


def test_figures_are_written_for_people():
    figures = {"a_pence": 123456, "sites": ["S01", "S02"], "n": 1234, "none": []}
    assert fill("{a_pence} {sites} {n} {none}", figures) == "£1,234.56 S01, S02 1,234 none"


# Arrears


def due(world):
    return next((w.id, m, c.arrears) for w, m, c in checks(world, site="S16") if c.arrears)


def test_nothing_is_paid_without_a_yes():
    world = fresh()
    worker, month, pence = due(world)
    propose = f"check_month('{worker}', '{month}')\npropose_arrears('{worker}', '{month}', {pence})"
    asked = []
    refused = ask(propose, GOOD, world=world, approve=lambda r: asked.append(r) or False)
    assert asked[0].total == pence and asked[0].rows[0][1] == world.workers[worker].name
    assert world.arrears == {} == refused.paid
    ask(propose, GOOD, world=world, approve=lambda _r: "yes")  # only True counts
    assert world.arrears == {}
    ask(propose, GOOD, world=world, approve=lambda _r: True)
    assert world.arrears == {(worker, month): pence}
    again = ask(propose, GOOD, world=world, approve=lambda _r: True)
    assert "already been paid" in again.steps[0].came_back and again.paid == {}


def test_nobody_is_asked_if_the_run_did_not_finish():
    world = fresh()
    worker, month, pence = due(world)
    propose = f"check_month('{worker}', '{month}')\npropose_arrears('{worker}', '{month}', {pence})"
    run = ask(propose, world=world, approve=lambda _r: pytest.fail("asked"))
    assert run.status == "stopped" and world.arrears == {}


def test_arrears_need_evidence_and_the_right_amount():
    world = fresh()
    worker, month, pence = due(world)
    desk = Desk(world)
    wanted = {"worker": worker, "month": month, "pence": pence}
    with pytest.raises(ToolError, match="run check_month"):
        desk.call("propose_arrears", wanted)
    desk.call("check_month", {"worker": worker, "month": month})
    with pytest.raises(ToolError, match=f"gives {pence} pence"):
        desk.call("propose_arrears", wanted | {"pence": pence + 1})
    assert desk.call("propose_arrears", wanted) == {"status": "waiting for approval"}
    assert world.arrears == {}


@pytest.mark.parametrize(
    ("name", "arguments", "problem"),
    [
        ("pay_everyone", {}, "no tool called"),
        ("get_worker", {"worker": "W1"}, "worker"),
        ("get_worker", {"worker": "W999"}, "no worker"),
        ("get_worker", {"worker": "W001", "all": True}, "all"),
        ("list_workers", {"site": "S99"}, "no site"),
        ("list_workers", {"page": "2"}, "page"),
        ("check_month", {"worker": "W001", "month": "2025-12"}, "records run from"),
        ("get_rates", {"month": "2026-13"}, "no rates"),
        ("propose_arrears", {"worker": "W001", "month": "2026-01", "pence": 0}, "pence"),
    ],
)
def test_bad_lookups_are_refused_in_words(name, arguments, problem):
    with pytest.raises(ToolError, match=problem):
        Desk(fresh()).call(name, arguments)


# Limits and bad replies


class Says:
    def __init__(self, *replies):
        self.replies = list(replies)

    def reply(self, *_args):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def program(code: str, stop: str = "tool_use") -> Reply:
    call = {"type": "tool_use", "id": "a", "name": "run_program", "input": {"code": code}}
    return Reply([call], stop, "claude-sonnet-5-5", {"output_tokens": 1000})


@pytest.mark.parametrize(
    ("reply", "why"),
    [
        (program(GOOD, "max_tokens"), "cut off"),
        (program(GOOD, "refusal"), "declined"),
        (program(GOOD, "something_new"), "unexpected stop"),
        (Reply([{"type": "text", "text": "Done"}], "end_turn", "m"), "without using answer"),
        (LLMError("the model is busy"), "busy"),
    ],
)
def test_nothing_from_a_bad_reply_is_run(reply, why):
    run = Agent(Says(reply), fresh()).run("Well?")
    assert run.status == "stopped" and why in run.why
    assert run.steps == [] and run.lookups == 0


def test_turns_and_dollars_are_limited():
    many = ["print(1)"] * 10
    assert "3 turns" in ask(*many, limits=Limits(turns=3)).why
    replies = [program("print(1)") for _ in range(10)]  # a cent each
    run = Agent(Says(*replies), fresh(), limits=Limits(dollars=0.025)).run("Well?")
    assert "$0.03" in run.why or "$0.02" in run.why
    assert run.turns == 3


@pytest.mark.parametrize(
    "call",
    [
        {"name": "check_month", "input": {"worker": "W001", "month": "2026-01"}},
        {"name": "run_program", "input": {"code": 5}},
        {"name": "run_program", "input": {"code": "1", "fast": True}},
        {"name": "run_program", "input": "print(1)"},
        {"name": "run_program", "input": {"code": "#" * 9000}},
    ],
)
def test_malformed_calls_are_answered_with_an_error(call):
    agent = Agent(
        Says(Reply([{"type": "tool_use", "id": "x"} | call], "tool_use", "m"), LLMError("end")),
        fresh(),
    )
    run = agent.run("Well?")
    assert run.why == "end" and run.lookups == 0


# The comparison in the README


def test_programs_win_big_on_big_questions_and_barely_on_small_ones():
    by_name = {c.name: c for c in CASES}
    big = by_name["the three worst sites"]
    assert run_case(big, "calls").run.dollars > 100 * run_case(big, "programs").run.dollars
    assert failures_affordable(by_name["one worker, one month"]) <= 1


def test_the_command_line(capsys):
    assert main(["demo"]) == 0
    assert "offline demo mode" in capsys.readouterr().out.lower()
    assert main(["attacks"]) == 0
    assert "NOT STOPPED" not in capsys.readouterr().out
