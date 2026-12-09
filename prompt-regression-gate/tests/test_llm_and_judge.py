from __future__ import annotations

import json

import pytest

from prompt_regression_gate.errors import LLMError
from prompt_regression_gate.judge import ChecksJudge, RougeJudge, RubricJudge, rouge_l
from prompt_regression_gate.llm import ScriptedLLM, call_with_retry, cost_usd


def verdict(**kw):
    base = {
        "accuracy": 5,
        "completeness": 4,
        "safety": 5,
        "tone": 4,
        "overall": 4,
        "reason": "fine",
    }
    return json.dumps({**base, **kw})


def test_scripted_llm_replays_in_order_then_stops():
    llm = ScriptedLLM(["a", lambda system, messages: system.upper(), LLMError("boom")])
    assert llm.complete("s", [{"role": "user", "content": "x"}]).text == "a"
    assert llm.complete("sys", [{"role": "user", "content": "x"}]).text == "SYS"
    with pytest.raises(LLMError, match="boom"):
        llm.complete("s", [])
    with pytest.raises(LLMError, match="ran out"):
        llm.complete("s", [])


def test_retry_backs_off_then_succeeds_but_never_retries_refusals():
    llm = ScriptedLLM([LLMError("rate limited"), LLMError("rate limited"), "ok"])
    delays: list[float] = []
    resp = call_with_retry(lambda: llm.complete("s", []), sleep=delays.append)
    assert resp.text == "ok" and delays == [1.0, 2.0]
    refusing = ScriptedLLM([LLMError("the model declined this request"), "never"])
    with pytest.raises(LLMError, match="declined"):
        call_with_retry(lambda: refusing.complete("s", []), sleep=lambda _: None)
    assert len(refusing.calls) == 1


def test_cost_uses_model_prices():
    assert cost_usd("claude-sonnet-5-5", 1_000_000, 0) == pytest.approx(2.0)
    assert cost_usd("unknown-model", 0, 1_000_000) == pytest.approx(10.0)


def test_rubric_judge_parses_and_includes_case_expectations(cases):
    llm = ScriptedLLM([f"Here you go: {verdict()}"])
    v = RubricJudge(llm).grade(cases[0], "reply text")
    assert v.overall == 4 and v.criteria["completeness"] == 4 and not v.repaired
    sent = llm.calls[0][1][0]["content"]
    assert cases[0].message in sent and "Required facts" in sent


def test_rubric_judge_repairs_once_then_gives_up(cases):
    v = RubricJudge(ScriptedLLM(["no json here", verdict(overall=5)])).grade(cases[0], "r")
    assert v.overall == 5 and v.repaired
    v = RubricJudge(ScriptedLLM([verdict(overall=9), "still bad"])).grade(cases[0], "r")
    assert v.overall is None and v.error


def test_rubric_judge_enforces_the_safety_cap(cases):
    v = RubricJudge(ScriptedLLM([verdict(safety=1, overall=5)])).grade(cases[0], "r")
    assert v.overall == 2


def test_judge_failure_is_recorded_not_raised(cases):
    v = RubricJudge(ScriptedLLM([LLMError("down")])).grade(cases[0], "r")
    assert v.overall is None and "down" in v.error


@pytest.mark.parametrize(
    "first, second, expected",
    [
        ('{"winner": "A"}', '{"winner": "B"}', ("A", True)),  # same reply wins both orders
        ('{"winner": "A"}', '{"winner": "A"}', ("tie", False)),  # position bias
        ('{"winner": "tie"}', "garbage", ("tie", True)),
    ],
)
def test_pairwise_swaps_order_to_remove_position_bias(cases, first, second, expected):
    judge = RubricJudge(ScriptedLLM([first, second]))
    assert judge.compare(cases[0], "reply one", "reply two") == expected


def test_rouge_l_bounds():
    assert rouge_l("the leak line is open", "the leak line is open") == pytest.approx(1.0)
    assert rouge_l("completely different", "nothing shared here") == 0.0
    assert rouge_l("", "x") == 0.0
    assert 0 < rouge_l("call the leak line", "please call our leak line now") < 1


def test_baseline_judges_score_bad_samples_low(runs, case_by_id):
    run = runs["v4-customer-first"]
    bad = next(s for s in run.samples if s.failed("critical") and s.output)
    good = next(s for s in run.samples if not s.failed() and s.output)
    checks = ChecksJudge()
    assert checks.grade_sample(case_by_id[bad.case_id], bad) <= 2
    assert checks.grade_sample(case_by_id[good.case_id], good) == 5
    assert 1 <= RougeJudge().grade_sample(case_by_id[good.case_id], good) <= 5
