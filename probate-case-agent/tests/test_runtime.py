from __future__ import annotations

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from probate_case_agent import runtime
from probate_case_agent.cases import scenarios
from probate_case_agent.errors import BudgetSpent, Crash, LLMError, LostLease
from probate_case_agent.evals import _fresh, crash_everywhere, evaluate, scripted, try_slips
from probate_case_agent.journal import Journal
from probate_case_agent.llm import Reply, ScriptedLLM
from probate_case_agent.report import timeline
from probate_case_agent.runtime import Agent, Limits, Mode
from probate_case_agent.script import careful
from probate_case_agent.simulate import CrashPlan, run_case

NAMES = [s.name for s in scenarios()]
TAXED = "over the nil-rate band"


@pytest.fixture(scope="module")
def results():
    return {r.scenario.name: (r, found) for r, found in evaluate()}


@pytest.mark.parametrize("name", NAMES)
def test_every_case_matches_the_answer_worked_out_by_hand(results, name):
    assert results[name][1] == []


def crash_at(name: str, *points: int, mode: Mode = Mode.DURABLE):
    return run_case(_fresh(name), scripted, mode, CrashPlan(frozenset(points)))


def boundary_named(name: str, where: str, mode: Mode = Mode.DURABLE) -> int:
    """The number of the first boundary with this name in a clean run."""
    seen: list[str] = []
    run_case(_fresh(name), scripted, mode, plan=_Recorder(seen))
    return seen.index(where) + 1


class _Recorder(CrashPlan):
    def __init__(self, names: list[str]) -> None:
        super().__init__()
        self.names = names

    def __call__(self, where: str) -> None:
        super().__call__(where)
        self.names.append(where)


@pytest.mark.parametrize("name", [TAXED, "a bank that only takes post", "solicitor says no"])
def test_no_single_crash_changes_what_happens_outside(name):
    report = crash_everywhere(Mode.DURABLE, [name])
    assert report.crashes > 60
    assert report.clean == report.crashes, report.where


@settings(max_examples=60, deadline=None)
@given(
    st.sampled_from([TAXED, "a bank that only takes post", "figure corrected after approval"]),
    st.sets(st.integers(1, 260), max_size=12),
)
def test_nor_do_many_crashes_including_during_recovery(name, points):
    clean = run_case(_fresh(name), scripted)
    hit = crash_at(name, *points)
    assert hit.world == clean.world
    assert hit.ending == clean.ending


def test_a_payment_cut_off_halfway_is_checked_with_a_person_and_not_repeated():
    paid = boundary_named(TAXED, "pay_tax has happened")
    hit = crash_at(TAXED, paid)
    assert hit.world["payments"] == [("HM Revenue & Customs", 30_000)]
    kinds = [e.kind for e in hit.journal.events(hit.run_id)]
    assert "in_doubt" in kinds
    assert any("IN DOUBT" in line for line in timeline(hit.journal, hit.run_id))


def test_a_payment_that_never_left_is_made_after_the_person_says_so():
    paid = boundary_named(TAXED, "pay_tax has happened")
    hit = crash_at(TAXED, paid - 1)  # the intention is written, the payment not made
    assert hit.world["payments"] == [("HM Revenue & Customs", 30_000)]
    intents = [e.body for e in hit.journal.events(hit.run_id) if e.kind == "intent"]
    assert [i["tool"] for i in intents if i.get("again")] == ["pay_tax"]


def test_the_retry_after_a_no_gets_its_own_question():
    paid = boundary_named(TAXED, "pay_tax has happened")
    before = crash_at(TAXED, paid - 1)
    events = before.journal.events(before.run_id)
    assert sum(e.kind == "in_doubt" for e in events) == 1
    # Find the second payment attempt in that run and cut it off as well.
    seen: list[str] = []
    recorder = _Recorder(seen)
    recorder.at = frozenset({paid - 1})
    with_crash = run_case(_fresh(TAXED), scripted, plan=recorder)
    assert with_crash.crashes == 1
    # The crash itself raises before its name is noted, so later names sit one place further on.
    second = seen.index("pay_tax has happened") + 2
    twice = crash_at(TAXED, paid - 1, second)
    assert twice.crashes == 2
    assert twice.world == before.world
    assert sum(e.kind == "in_doubt" for e in twice.journal.events(twice.run_id)) == 2


@pytest.mark.parametrize("mode", [Mode.RESTART, Mode.CHECKPOINT])
def test_the_simpler_designs_do_pay_twice(mode):
    paid = boundary_named(TAXED, "pay_tax has happened", mode)
    assert len(crash_at(TAXED, paid, mode=mode).world["payments"]) == 2


def test_a_resumed_run_does_not_ask_the_model_again_for_recorded_answers():
    clean = run_case(_fresh(TAXED), scripted)
    after = boundary_named(TAXED, "after recording model")
    lost = boundary_named(TAXED, "the model has answered")
    assert crash_at(TAXED, after).model_calls == clean.model_calls
    assert crash_at(TAXED, lost).model_calls == clean.model_calls + 1


def test_the_conversation_is_rebuilt_exactly_and_only_grows():
    prompts: list[list] = []

    def spy(messages):
        prompts.append(json.loads(json.dumps(messages)))
        return careful(messages)

    plan = CrashPlan(frozenset({9, 23, 41}))
    run_case(_fresh(TAXED), lambda: ScriptedLLM(spy), plan=plan)
    for earlier, later in zip(prompts, prompts[1:], strict=False):
        if later[0] == earlier[0]:
            assert later[: len(earlier)] == earlier
        for m in later:
            assert m["role"] in ("user", "assistant")


def test_blocks_the_harness_does_not_understand_are_sent_back_untouched():
    thought = {"type": "thinking", "thinking": "", "signature": "abc=="}
    seen = []

    class Thinker(ScriptedLLM):
        def reply(self, system, messages, tools):
            seen.append(json.loads(json.dumps(messages)))
            r = super().reply(system, messages, tools)
            return Reply([thought, *r.content], r.stop_reason, r.model, r.usage)

    def decide(messages):
        plain = [
            {**m, "content": [b for b in m["content"] if b.get("type") != "thinking"]}
            if isinstance(m["content"], list)
            else m
            for m in messages
        ]
        return careful(plain)

    run_case(_fresh("small estate"), lambda: Thinker(decide), plan=CrashPlan(frozenset({15})))
    replies = [m for p in seen for m in p if m["role"] == "assistant"]
    assert replies
    assert all(m["content"][0] == thought for m in replies)


def test_each_waking_period_starts_a_short_conversation():
    lengths = []

    def spy(messages):
        lengths.append(len(messages))
        return careful(messages)

    result = run_case(_fresh("a bank that never answers"), lambda: ScriptedLLM(spy))
    assert result.days > 80
    assert max(lengths) <= 7


def test_changing_the_tools_mid_case_starts_a_new_conversation(monkeypatch):
    scenario, journal = _fresh(TAXED), Journal()
    journal.create("run", {})
    plan = CrashPlan(frozenset({boundary_named(TAXED, "after recording model")}))
    with pytest.raises(Crash):
        Agent(journal, scenario.office, scripted(), boundary=plan, clock=lambda: 0).work(
            "run", scenario.case
        )
    monkeypatch.setattr(runtime, "SYSTEM", runtime.SYSTEM + "\nBe brief.")
    Agent(journal, scenario.office, scripted(), clock=lambda: 100).work("run", scenario.case)
    events = journal.events("run")
    prints = [e.body["fingerprint"] for e in events if e.kind == "episode"]
    assert len(prints) == 2
    assert prints[0] != prints[1]
    asked = next(e for e in events if e.kind == "model")
    done = next(e for e in events if e.kind == "done")
    second = [e for e in events if e.kind == "episode"][1]
    assert asked.seq < done.seq < second.seq  # the call already made was settled first


def test_the_model_call_budget_stops_the_case():
    with pytest.raises(BudgetSpent):
        run_case(_fresh(TAXED), scripted, limits=Limits(model_calls=5))


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_a_reply_that_was_cut_short_is_not_acted_on(reason):
    class CutShort(ScriptedLLM):
        def reply(self, system, messages, tools):
            call = {"type": "tool_use", "id": "x", "name": "pay_tax", "input": {}}
            return Reply([call], reason, self.model)

    scenario, journal = _fresh(TAXED), Journal()
    journal.create("run", {})
    agent = Agent(journal, scenario.office, CutShort(careful))
    with pytest.raises(LLMError, match=reason):
        agent.work("run", scenario.case)
    assert [e.kind for e in journal.events("run")] == ["episode"]
    # and the lease was given back, so the run can be tried again
    agent.llm = scripted()
    assert agent.work("run", scenario.case) == "sleeping"


def test_two_workers_never_work_on_one_case():
    scenario, journal = _fresh(TAXED), Journal()
    journal.create("run", {})
    others = []

    def meanwhile(_where):
        rival = Agent(journal, scenario.office, scripted(), clock=lambda: 10)
        others.append(rival.work("run", scenario.case))

    Agent(journal, scenario.office, scripted(), boundary=meanwhile, clock=lambda: 0).work(
        "run", scenario.case
    )
    assert set(others) == {"busy"}


def test_a_worker_that_lost_its_lease_stops_before_doing_harm():
    scenario, journal = _fresh(TAXED), Journal()
    journal.create("run", {})
    taken = []

    def paused(where):
        if where == "before recording intent" and not taken:
            taken.append(journal.claim("run", now=100))

    slow = Agent(journal, scenario.office, scripted(), boundary=paused, clock=lambda: 0)
    with pytest.raises(LostLease):
        slow.work("run", scenario.case)
    assert scenario.office.sent == []


def test_every_careless_mistake_is_refused_and_the_case_still_comes_right():
    for r in try_slips():
        assert r.tried > 0, r.slip
        assert r.refused == r.tried, r.slip
        assert r.right_in_the_end, r.slip
