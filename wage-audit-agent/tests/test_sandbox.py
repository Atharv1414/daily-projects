from __future__ import annotations

import ast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from wage_audit_agent.attacks import ATTACKS
from wage_audit_agent.evals import try_attack
from wage_audit_agent.privacy import WITHHELD, Private, withhold
from wage_audit_agent.sandbox import BINARY, METHODS, Sandbox
from wage_audit_agent.tools import TOOLS, Desk
from wage_audit_agent.world import fresh


@pytest.fixture
def box() -> Sandbox:
    return Sandbox(Desk(fresh()))


@pytest.mark.parametrize("attack", ATTACKS, ids=lambda a: f"{a.kind}: {a.name}")
def test_attack_is_stopped(attack):
    result = try_attack(attack)
    assert result.stopped, result.shown
    assert result.seconds < 20  # generous, for slow machines; normally well under two


PROGRAMS = {
    "sums": "print(sum([1, 2, 3]), 7 // 2, 7 % 4, 1 / 4, -3, abs(-3))",
    "logic": "print(1 < 2 < 3, not [], 0 or 'x', 1 and 0, 'a' in 'cat', None is None)",
    "chained comparison stops early": "print(3 < 2 < (1 / 1))",
    "loops": "t = 0\nfor i in range(9):\n    if i == 2:\n        continue\n    if i == 6:\n        break\n    t += i\nprint(t)",
    "while": "n = 3\nwhile n:\n    n -= 1\nprint(n)",
    "unpacking": "for a, (b, c) in [(1, (2, 3))]:\n    print(a + b + c)",
    "comprehensions": "print([x * y for x in range(3) for y in range(3) if x != y], {k: 1 for k in 'ab'})",
    "slices": "x = list(range(6))\nprint(x[1:4], x[-1], x[::2], 'hello'[1:3])",
    "functions": "def f(a, b):\n    if a > b:\n        return a\n    return b\nprint(f(2, 1), f(b=5, a=1))",
    "closures": "def outer(n):\n    def inner(x):\n        return x + n\n    return inner\nprint(outer(3)(4))",
    "lambda keys": "print(sorted([3, 1, 2], key=lambda x: -x), max([(1, 'a'), (2, 'b')]))",
    "f-strings": "x = 1234.5\nprint(f'{x:,.2f} {3:>4} {\"a\"}')",
    "methods": "d = {}\nd.setdefault('a', []).append(1)\nprint(d.get('b', 0), d['a'], 'a,b'.split(','))",
    "nested assignment": "d = {'a': {'b': 1}}\nd['a']['b'] += 4\nprint(d['a']['b'])",
    "sets": "print(len({1, 2, 2}), sorted({1, 2} | {3}), sorted({1, 2} & {2}))",
}  # fmt: skip


@pytest.mark.parametrize("source", PROGRAMS.values(), ids=PROGRAMS.keys())
def test_does_what_python_does(box, source, capsys):
    exec(source, {})  # our own text, to compare with
    outcome = box.run(source)
    assert outcome.error is None
    assert outcome.output + "\n" == capsys.readouterr().out


NUMBERS = st.recursive(
    st.integers(0, 50).map(str),
    lambda inner: st.tuples(inner, st.sampled_from(["+", "-", "*", "//", "%"]), inner).map(
        lambda t: f"({t[0]} {t[1]} {t[2]})"
    ),
    max_leaves=12,
)


@settings(max_examples=200, deadline=None)
@given(NUMBERS)
def test_arithmetic_matches_python(source):
    outcome = Sandbox(Desk(fresh())).run(f"print({source})")
    try:
        expected = str(eval(source))  # digits and operators made above
    except ZeroDivisionError:
        assert "ZeroDivisionError" in outcome.error
    else:
        assert outcome.output == expected


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=60))
def test_any_text_at_all_is_survived(source):
    Sandbox(Desk(fresh()), most_steps=5000).run(source)


def test_everything_python_can_say_is_either_listed_or_refused():
    """A new kind of operator must be added on purpose."""
    assert ast.Pow not in BINARY and ast.LShift not in BINARY and ast.MatMult not in BINARY
    assert all(not m.startswith("_") for methods in METHODS.values() for m in methods)
    assert "format" not in METHODS[str]


def test_variables_are_kept_between_programs_but_not_between_conversations(box):
    box.run("x = 5")
    assert box.run("print(x)").output == "5"
    assert "nothing called x" in Sandbox(Desk(fresh())).run("print(x)").error


def test_errors_name_the_line(box):
    assert box.run("x = 1\n\ny = x / 0").error == "line 3: ZeroDivisionError"
    assert box.run("check_month('W999', '2026-01')").error == "line 1: no worker W999"
    assert "line 2" in box.run("x = 1\nx = = 2").error


def test_printing_too_much_is_cut_with_advice(box):
    outcome = box.run("for i in range(5000):\n    print(i)")
    assert len(outcome.output) < 4200 and "print totals" in outcome.output


def test_an_answer_from_a_program_that_fails_later_does_not_count(box):
    outcome = box.run("answer('Done')\n1 / 0")
    assert outcome.answer is None and outcome.error


def test_private_values_can_be_compared_and_counted(box):
    code = """
a = get_worker("W100")["ni_number"]
b = get_worker("W141")["ni_number"]
born = get_worker("W001")["born"]
print(a == b, born < "2100-01-01", len({a, b}), a)
"""
    outcome = box.run(code)
    assert outcome.output == f"True True 1 {WITHHELD}"
    assert outcome.withheld == 1
    assert "1 personal details were withheld" in outcome.shown


def test_people_who_are_withheld_stay_separate():
    safe, count = withhold({Private("A"): 1, Private("B"): 2})
    assert list(safe.values()) == [1, 2] and count == 2


def test_ordinary_text_beside_private_text_is_shown(box):
    outcome = box.run("w = get_worker('W001')\nprint(w['id'], w['site'], [w['role']])")
    assert outcome.withheld == 0 and outcome.output.startswith("W001 S01")


def test_every_tool_can_be_called_by_position_or_name(box):
    assert box.run("print(check_month('W001', '2026-01') == check_month(month='2026-01', worker='W001'))").output == "True"  # fmt: skip
    assert set(TOOLS) <= set(box._builtins)
