import json

import pytest
from conftest import NOW

from revision_memory_agent.agent import SAFE_REPLY, Coach
from revision_memory_agent.cli import main
from revision_memory_agent.domain import MemoryKind
from revision_memory_agent.llm import ScriptedLLM, Turn
from revision_memory_agent.scenarios import (
    LEARNER,
    SESSION_1,
    SESSION_1_AT,
    SESSION_2,
    SESSION_2_AT,
    demo_llm,
)


def coach(store, turns, **kw):
    return Coach(ScriptedLLM({"coach": turns}), store, **kw)


def test_demo_runs_both_sessions_and_remembers_across_them(store):
    store.upsert_learner(LEARNER)
    c = Coach(demo_llm(), store, approver=lambda r: True)
    s1 = c.run_session("L001", "s1", SESSION_1, SESSION_1_AT)
    s2 = c.run_session("L001", "s2", SESSION_2, SESSION_2_AT)
    assert s1.stopped == "completed" and s2.handed_off
    recalled = [s for s in c.tracer.spans if s.name == "recall_memory"]
    assert "2ab" in recalled[0].detail  # last week's misconception came back
    active = {m.text for m, _ in store.memories("L001")}
    assert "Maths mock exam moved to 21 May" in active and "Maths mock exam on 14 May" not in active
    assert not any("07700" in t for t in active)


def test_safeguarding_screen_hands_off_before_the_model_is_called(store):
    llm = ScriptedLLM({"coach": []})
    result = Coach(llm, store).run_session("L001", "s", ["I want to die"], NOW)
    assert result.handed_off and result.turns[0].reply == SAFE_REPLY
    assert llm.calls == {}
    assert len(store.escalations("L001")) == 1


def test_model_can_escalate_and_the_turn_ends(store):
    turns = [Turn(calls=[("escalate_to_safeguarding_lead", {"category": "wellbeing"})])]
    result = coach(store, turns).run_session(
        "L001", "s", ["I don't really want to talk about home"], NOW
    )
    assert result.handed_off and result.stopped == "handed_off"


def test_step_budget_stops_a_looping_model(store):
    loop = [Turn(calls=[("get_progress", {})]) for _ in range(5)]
    result = coach(store, loop, max_steps=3).run_session("L001", "s", ["hello"], NOW)
    assert result.stopped.startswith("stopped: no final answer within 3 steps")


def test_unknown_tool_and_bad_input_come_back_as_errors_not_crashes(store):
    turns = [
        Turn(calls=[("delete_learner", {"id": "L001"}), ("get_question", {"topic_id": "banana"})]),
        Turn(final="Sorry about that."),
    ]
    c = coach(store, turns)
    result = c.run_session("L001", "s", ["hi"], NOW)
    assert result.turns[0].reply == "Sorry about that."
    errors = [s for s in c.tracer.spans if s.kind == "tool" and not s.ok]
    assert [s.name for s in errors] == ["delete_learner", "get_question"]


def test_parent_message_needs_teacher_approval(store):
    turns = [
        Turn(calls=[("notify_parent", {"message": "Priya did brilliantly today on fractions."})]),
        Turn(final="Done."),
    ]
    c = coach(store, turns)  # default approver denies
    c.run_session("L001", "s", ["thanks"], NOW)
    tool_span = next(s for s in c.tracer.spans if s.name == "notify_parent")
    assert json.loads(tool_span.detail)["sent"] is False
    assert store.audit_entries("L001")[-1]["action"] == "approval_denied"


def test_memories_are_injected_as_quoted_data(store):
    from revision_memory_agent.domain import MemoryCandidate
    from revision_memory_agent.memory import LongTermMemory

    LongTermMemory(store).write(
        "L001", MemoryCandidate(kind=MemoryKind.PREFERENCE, text="Likes worked examples"), NOW
    )
    llm = ScriptedLLM({"coach": [Turn(final="Hi!")]})
    seen = {}
    original = llm.complete

    def spy(role, system, messages, tools):
        seen["first"] = messages[0]["content"]
        return original(role, system, messages, tools)

    llm.complete = spy
    Coach(llm, store).run_session("L001", "s", ["can we use examples?"], NOW)
    assert seen["first"].startswith("<memories>") and "Likes worked examples" in seen["first"]


def test_episode_summary_written_from_attempts_only(store):
    turns = [
        Turn(calls=[("get_question", {"topic_id": "A3"})]),
        Turn(final="Solve it."),
        Turn(calls=[("mark_answer", {"question_id": "A3-1", "answer": "5"})]),
        Turn(final="Yes!"),
    ]
    result = coach(store, turns).run_session("L001", "s", ["equations please", "5"], NOW)
    episode = store.memory(result.episode_memory_id)
    assert episode.kind is MemoryKind.EPISODE and "solving linear equations 1/1" in episode.text


def test_no_attempts_means_no_episode(store):
    result = coach(store, [Turn(final="Hello!")]).run_session("L001", "s", ["hi"], NOW)
    assert result.episode_memory_id is None


def test_unknown_learner_is_rejected(store):
    with pytest.raises(ValueError):
        coach(store, []).run_session("L999", "s", ["hi"], NOW)


def test_cli_demo_and_eval_run_offline(capsys, tmp_path):
    assert main(["demo", "--trace", str(tmp_path / "t.html")]) == 0
    out = capsys.readouterr().out
    assert "Offline demo mode" in out and "superseded by" in out
    assert (tmp_path / "t.html").read_text().startswith("<!doctype html>")
    assert main(["eval"]) == 0
    assert "pass rate" in capsys.readouterr().out
