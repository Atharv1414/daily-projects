import pytest

from completion_desk_agent.errors import PlanError
from completion_desk_agent.interpreter import MAX_STEPS
from completion_desk_agent.language import parse


@pytest.mark.parametrize(
    "plan",
    [
        "import os",
        "from os import system",
        "def f(): pass",
        "f = lambda: 1",
        "while True: pass",
        "x = [i for i in y]",
        "x = {'a': 1}",
        "x = (1).__class__",
        "x = case._fields",
        "case.address.format(x=1)",
        "get_case(**x)",
        "x = 1.5",
        "x = b'a'",
        "x, y = 1, 2",
        "case.address = 'mine'",
        "x = 2 ** 99999999",
        "x = 1 < y < 3",
        "x = f'{y!r}'",
        "x = f'{y:>999999999}'",
        "for x in y: pass\nelse: pass",
        "try:\n  x = 1\nexcept Exception: pass",
        "del x",
        "global x",
        "x := 1",
        "x = '" + "a" * 7000 + "'",
    ],
)
def test_anything_outside_the_language_is_refused_before_it_runs(plan):
    with pytest.raises(PlanError):
        parse(plan)


def test_a_bad_last_line_stops_the_first(desk):
    with pytest.raises(PlanError):
        desk.run('add_note(case_ref="PM-0001", text="hello")\nimport os')
    assert desk.did == []


def test_arithmetic_text_and_branches(desk):
    names = desk.run(
        """
total = 2 * 150 + 5 - 1
words = f"{money(total * 100)} for {count(['a', 'b'])}"
if total > 300 and not total == 5:
    size = "big"
else:
    size = "small"
last = ["a", "b"][-1]
choice = "yes" if "b" in ["a", "b"] else "no"
"""
    )
    assert names["words"].value == "£304.00 for 2"
    assert (names["size"].value, names["last"].value, names["choice"].value) == ("big", "b", "yes")


@pytest.mark.parametrize(
    ("plan", "says"),
    [
        ("x = y", "no value"),
        ("x = 'a' + 1", "do not work together"),
        ("x = [1][5]", "do not work together"),
        ("x = open('f')", "name every argument"),
        ("x = open(file='f')", "no such tool"),
        ("x = money('5')", "whole number"),
        ("x = money()", "wrong arguments"),
        ("for x in 5:\n    pass", "only lists"),
        ("x = get_case(case_ref='PM-0001').salary", "no field"),
        ("x = f\"{get_case(case_ref='PM-0001')}\"", "single field"),
        ("x = 'a' * 99999", "very long"),
    ],
)
def test_mistakes_get_a_plain_answer(desk, plan, says):
    with pytest.raises(Exception, match=says):
        desk.run(plan)


def test_a_plan_cannot_run_for_ever(desk):
    fifty = "[" + ",".join(["1"] * 50) + "]"
    plan = f"for a in {fifty}:\n    for b in {fifty}:\n        x = 1"
    with pytest.raises(PlanError, match=str(MAX_STEPS)):
        desk.run(plan)
