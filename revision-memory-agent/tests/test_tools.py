from datetime import datetime, timedelta

import pytest
from conftest import NOW

from revision_memory_agent.domain import ReviewState
from revision_memory_agent.errors import ToolInputError, ToolNotAllowed
from revision_memory_agent.evals import report, run_policy_eval, run_retrieval_eval
from revision_memory_agent.memory import LongTermMemory
from revision_memory_agent.policy import redact, screen
from revision_memory_agent.scheduler import quality, update
from revision_memory_agent.syllabus import QUESTIONS, TOPICS, mark, topics_matching
from revision_memory_agent.tools import COACH_ALLOWLIST, TOOLS, ToolContext, execute


@pytest.fixture
def ctx(store):
    return ToolContext(store, LongTermMemory(store), "L001", "s1", NOW)


def test_every_tool_schema_is_a_valid_object_schema():
    for tool in TOOLS.values():
        schema = tool.schema()["input_schema"]
        assert schema["type"] == "object" and "properties" in schema


def test_question_then_mark_records_attempt_and_schedules_review(ctx, store):
    q = __import__("json").loads(execute(ctx, "get_question", {"topic_id": "A1"}, COACH_ALLOWLIST))
    assert "answer" not in q
    out = __import__("json").loads(
        execute(
            ctx, "mark_answer", {"question_id": q["question_id"], "answer": "6"}, COACH_ALLOWLIST
        )
    )
    assert out["correct"] is True
    assert store.review("L001", "A1").due == NOW + timedelta(days=1)


def test_cannot_mark_a_question_that_was_not_set(ctx):
    with pytest.raises(ToolInputError):
        execute(ctx, "mark_answer", {"question_id": "A1-1", "answer": "6"}, COACH_ALLOWLIST)


def test_foundation_learner_gets_no_higher_only_topics(store):
    ctx = ToolContext(store, LongTermMemory(store), "L002", "s1", NOW)
    with pytest.raises(ToolInputError, match="Higher tier only"):
        execute(ctx, "get_question", {"topic_id": "N3"}, COACH_ALLOWLIST)


def test_allowlist_is_enforced(ctx):
    with pytest.raises(ToolNotAllowed):
        execute(
            ctx, "notify_parent", {"message": "hello there parent"}, frozenset({"get_progress"})
        )


def test_model_cannot_write_episodes_itself(ctx):
    with pytest.raises(ToolInputError):
        execute(ctx, "save_memory", {"kind": "episode", "text": "I did great"}, COACH_ALLOWLIST)


def test_parent_message_with_contact_details_is_refused(ctx):
    ctx.approver = lambda r: True
    with pytest.raises(ToolInputError, match="personal details"):
        execute(ctx, "notify_parent", {"message": "Call 07700 900123 about Priya"}, COACH_ALLOWLIST)


@pytest.mark.parametrize(
    "given,question,ok",
    [
        ("37.5%", "N1-1", True),
        ("£69", "N1-2", True),
        ("69.00", "N1-2", True),
        ("-4", "N2-2", True),
        ("−4", "N2-2", True),
        ("4", "N2-2", False),
        ("ten", "G1-1", False),
    ],
)
def test_marking_is_tolerant_of_format_not_of_value(given, question, ok):
    assert mark(QUESTIONS[question], given) is ok


def test_every_question_has_a_known_topic_and_marks_its_own_answer():
    for q in QUESTIONS.values():
        assert q.topic_id in TOPICS and mark(q, q.answer)
    assert topics_matching("help with Pythagoras and the hypotenuse") == ["G1"]


@pytest.mark.parametrize("right,total,q", [(3, 3, 5), (3, 4, 4), (1, 2, 3), (1, 3, 2), (0, 2, 1)])
def test_quality_scale(right, total, q):
    assert quality(right, total) == q


def test_sm2_intervals_grow_and_reset_on_failure():
    s = ReviewState(learner_id="L001", topic_id="A1", due=NOW)
    days = []
    for _ in range(4):
        s = update(s, 5, NOW)
        days.append(s.interval_days)
    assert days[:2] == [1, 6] and days[3] > days[2] > 6
    assert update(s, 1, NOW).interval_days == 1
    with pytest.raises(ValueError):
        update(s, 7, datetime(2026, 1, 1))


def test_redaction_patterns():
    text, found = redact("Write to a.b@school.org, 12 Mill Lane, BK3 2LT, +44 7700 900123")
    assert found == ["[email]", "[phone]", "[postcode]", "[address]"]
    assert "@" not in text and "Mill" not in text


def test_screen_is_case_insensitive_for_safeguarding():
    from revision_memory_agent.domain import Decision, MemoryCandidate, MemoryKind

    assert (
        screen(MemoryCandidate(kind=MemoryKind.FACT, text="I SELF-HARM sometimes")).decision
        is Decision.ESCALATE
    )


def test_policy_eval_passes_every_case():
    assert all(case.expected == got for case, got in run_policy_eval())


def test_hybrid_retrieval_beats_both_baselines():
    recency, keyword, ours = run_retrieval_eval()
    assert ours.mrr > keyword.mrr > recency.mrr
    assert ours.hit_rate >= 0.75
    assert "hybrid + MMR (ours)" in report()
