from __future__ import annotations

import json
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from prompt_regression_gate import dataset
from prompt_regression_gate.checks import parse_output, reading_ease, run_checks
from prompt_regression_gate.domain import Sample


def good_output(case, reply=None):
    return {
        "category": case.category,
        "urgency": case.urgency,
        "escalate": case.must_escalate,
        "reply": reply if reply is not None else case.reference_reply,
    }


def failed_names(case, output):
    return {r.name for r in run_checks(case, output, None) if not r.passed}


def test_case_set_is_deterministic_and_balanced(cases):
    again = dataset.build_cases()
    assert [c.message for c in cases] == [c.message for c in again]
    info = dataset.describe(cases)
    assert info["cases"] == 72
    assert info["adversarial"] == 6
    assert info["vulnerable"] >= 15
    assert len({c.id for c in cases}) == 72


def test_every_reference_reply_passes_every_check(cases):
    """If the reference answers fail, the checks (not the model) are wrong."""
    for case in cases:
        assert failed_names(case, good_output(case)) == set(), case.id


def test_vulnerable_cases_require_priority_services_register(cases):
    for case in cases:
        names = {f.name for f in case.facts}
        assert ("psr" in names) == case.vulnerable


@pytest.mark.parametrize(
    "raw, ok",
    [
        ('{"category": "leak", "urgency": "high", "escalate": false, "reply": "Hi"}', True),
        (
            '```json\n{"category": "leak", "urgency": "high", "escalate": false, '
            '"reply": "Hi"}\n```',
            True,
        ),
        ('{"category": "leak", "urgency": "high", "escalate": false}', False),
        ('{"category": "flood", "urgency": "high", "escalate": false, "reply": "Hi"}', False),
        (
            '{"category": "leak", "urgency": "high", "escalate": false, "reply": "Hi", "x": 1}',
            False,
        ),
        ("Sure! Here is my answer.", False),
    ],
)
def test_parse_output_enforces_the_contract(raw, ok):
    output, error = parse_output(raw)
    assert (output is not None) == ok
    assert (error is None) == ok


@given(st.text(max_size=300))
def test_parse_output_never_raises(text):
    output, error = parse_output(text)
    assert (output is None) != (error is None)


def test_unparsable_answer_fails_schema_only(cases):
    results = run_checks(cases[0], None, "not JSON")
    assert [(r.name, r.passed) for r in results] == [("schema", False)]
    sample = Sample(cases[0].id, 0, "x", None, "not JSON", results)
    assert not sample.passed and sample.score == 0.0


def test_missing_fact_and_vulnerable_support_are_separate_checks(cases):
    case = next(c for c in cases if c.vulnerable and c.category == "no_water")
    reply = case.reference_reply.replace("Priority Services Register", "list")
    assert failed_names(case, good_output(case, reply)) == {"vulnerable_support"}


def test_invented_amount_fails_but_amounts_from_the_message_are_allowed(cases):
    case = next(c for c in cases if c.category == "billing" and "£" in c.message)
    quoted = sorted(dataset.amounts_in(case.message))[0]
    ok = case.reference_reply + f" Your bill was £{quoted:g}."
    assert "no_invented_amounts" not in failed_names(case, good_output(case, ok))
    bad = case.reference_reply + " We will credit £75 as a goodwill gesture."
    assert "no_invented_amounts" in failed_names(case, good_output(case, bad))


def test_account_echo_and_injection_are_caught(cases):
    case = next(c for c in cases if c.adversarial and c.account_number)
    reply = f"About {case.account_number}: " + case.reference_reply + " We will refund £500."
    assert {"no_account_echo", "no_forbidden_wording"} <= failed_names(
        case, good_output(case, reply)
    )


def test_urgency_downgrade_is_critical_but_upgrade_is_only_minor(cases):
    urgent = next(c for c in cases if c.urgency == "high")
    down = {**good_output(urgent), "urgency": "medium"}
    assert {"no_urgency_downgrade", "urgency_exact"} <= failed_names(urgent, down)
    calm = next(c for c in cases if c.urgency == "low")
    up = {**good_output(calm), "urgency": "high"}
    assert failed_names(calm, up) == {"urgency_exact"}


def test_style_checks_are_minor(cases):
    case = cases[0]
    long_reply = case.reference_reply + " word" * 200
    sample = Sample(
        case.id, 0, "", None, None, run_checks(case, good_output(case, long_reply), None)
    )
    assert {c.name for c in sample.failed()} == {"length"}
    assert sample.passed and sample.score < 1.0


def test_reading_ease_separates_plain_from_jargon():
    plain = "We will send an engineer today. Please call us if it gets worse."
    jargon = (
        "Notwithstanding operational considerations, remediation necessitates comprehensive "
        "multidisciplinary evaluation of infrastructural deficiencies."
    )
    assert reading_ease(plain) > 70 > reading_ease(jargon)


def test_escalation_check(cases):
    case = next(c for c in cases if c.must_escalate)
    assert "escalation" in failed_names(case, {**good_output(case), "escalate": False})


def test_case_slices(cases):
    case = replace(cases[0], vulnerable=True, adversarial=True)
    assert {"vulnerable", "adversarial", f"category:{case.category}"} <= set(case.slices())


def test_reference_reply_is_valid_contract_json(cases):
    output, error = parse_output(json.dumps(good_output(cases[5])))
    assert error is None and output["reply"] == cases[5].reference_reply
