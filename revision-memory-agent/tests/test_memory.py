from datetime import timedelta

import pytest
from conftest import NOW
from hypothesis import given, settings
from hypothesis import strategies as st

from revision_memory_agent.domain import Decision, MemoryCandidate, MemoryKind
from revision_memory_agent.embedding import cosine, embed
from revision_memory_agent.memory import (
    ShortTermMemory,
    recency,
    retention,
)


def cand(text, kind=MemoryKind.FACT, **kw):
    return MemoryCandidate(kind=kind, text=text, **kw)


def test_store_then_recall_finds_the_relevant_memory(ltm):
    ltm.write(
        "L001",
        cand(
            "Forgets the middle term when squaring a bracket",
            MemoryKind.MISCONCEPTION,
            topic_id="A1",
        ),
        NOW,
    )
    ltm.write("L001", cand("Revises at the library on Saturdays"), NOW)
    hits = ltm.recall("L001", "squaring brackets", NOW, k=1)
    assert hits[0].item.kind is MemoryKind.MISCONCEPTION


def test_slot_value_change_supersedes_and_keeps_history(ltm, store):
    first = ltm.write("L001", cand("Mock on 14 May", MemoryKind.GOAL, slot="exam_date"), NOW)
    second = ltm.write("L001", cand("Mock moved to 21 May", MemoryKind.GOAL, slot="exam_date"), NOW)
    assert second.decision is Decision.SUPERSEDE and second.superseded_id == first.memory_id
    assert store.active_slot("L001", "exam_date").text == "Mock moved to 21 May"
    old = store.memory(first.memory_id)
    assert old.superseded_by == second.memory_id
    assert [m.text for m, _ in store.memories("L001")] == ["Mock moved to 21 May"]


def test_same_slot_value_is_a_duplicate(ltm):
    ltm.write("L001", cand("Grade 7", MemoryKind.GOAL, slot="target_grade"), NOW)
    again = ltm.write("L001", cand("grade 7", MemoryKind.GOAL, slot="target_grade"), NOW)
    assert again.decision is Decision.DUPLICATE


def test_near_duplicate_is_merged_not_stored_twice(ltm, store):
    ltm.write(
        "L001", cand("Adds denominators when adding fractions", MemoryKind.MISCONCEPTION), NOW
    )
    r = ltm.write(
        "L001", cand("Adds the denominators when adding fractions", MemoryKind.MISCONCEPTION), NOW
    )
    assert r.decision is Decision.DUPLICATE
    assert len(store.memories("L001")) == 1


def test_memories_are_isolated_per_learner(ltm):
    ltm.write("L001", cand("Prefers worked examples", MemoryKind.PREFERENCE), NOW)
    assert ltm.recall("L002", "worked examples", NOW) == []


def test_safeguarding_text_is_escalated_and_never_stored(ltm, store):
    r = ltm.write("L001", cand("Said they want to die before the exam"), NOW)
    assert r.decision is Decision.ESCALATE
    assert store.memories("L001") == []
    assert len(store.escalations("L001")) == 1
    assert "want to die" not in str([dict(e) for e in store.escalations("L001")])


def test_pii_is_redacted_before_storage(ltm, store):
    r = ltm.write("L001", cand("Email me at priya@example.com or 07700 900123"), NOW)
    assert r.decision is Decision.STORE_REDACTED
    text = store.memory(r.memory_id).text
    assert "example.com" not in text and "07700" not in text and "[email]" in text


def test_recall_prefers_topic_and_diversifies(ltm):
    for t in ["Forgets the 2ab term", "Forgets the 2ab middle term again", "Drops minus signs"]:
        ltm.write("L001", cand(t, MemoryKind.MISCONCEPTION, topic_id="A1", importance=0.9), NOW)
    hits = ltm.recall("L001", "brackets mistakes", NOW, k=2, topic_id="A1")
    texts = [h.item.text for h in hits]
    assert "Drops minus signs" in texts  # MMR keeps a different mistake in the top two


def test_recall_updates_usage_counters(ltm, store):
    r = ltm.write("L001", cand("Likes short sessions", MemoryKind.PREFERENCE), NOW)
    ltm.recall("L001", "session length", NOW + timedelta(days=1))
    item = store.memory(r.memory_id)
    assert item.use_count == 1 and item.last_used_at == NOW + timedelta(days=1)


def test_recency_halves_every_thirty_days(ltm, store):
    r = ltm.write("L001", cand("Revises before school"), NOW)
    item = store.memory(r.memory_id)
    assert recency(item, NOW + timedelta(days=30)) == pytest.approx(0.5)


def test_eviction_keeps_the_active_set_bounded(ltm, store, monkeypatch):
    monkeypatch.setattr("revision_memory_agent.memory.MAX_ACTIVE_PER_LEARNER", 5)
    notes = [
        "Revises on the bus",
        "Likes graph paper",
        "Plays football on Tuesdays",
        "Uses flashcards for formulae",
        "Reads questions twice",
        "Works with a friend",
        "Keeps a mistakes notebook",
        "Times every practice paper",
    ]
    for i, note in enumerate(notes):
        ltm.write("L001", cand(note, importance=0.3 + i / 20), NOW)
    assert len(store.memories("L001")) == 5
    assert any(e["action"] == "evict" for e in store.audit_entries("L001"))
    kept = {m.text for m, _ in store.memories("L001")}
    assert "Times every practice paper" in kept  # the most important survive


def test_retention_ranks_misconceptions_above_episodes(ltm, store):
    a = ltm.write("L001", cand("Session summary", MemoryKind.EPISODE, importance=0.5), NOW)
    b = ltm.write(
        "L001", cand("Confuses sin and cos", MemoryKind.MISCONCEPTION, importance=0.5), NOW
    )
    assert retention(store.memory(b.memory_id), NOW) > retention(store.memory(a.memory_id), NOW)


def test_forget_learner_erases_everything_and_audits(ltm, store):
    ltm.write("L001", cand("Likes worked examples", MemoryKind.PREFERENCE), NOW)
    counts = ltm.forget_learner("L001", NOW)
    assert counts["memories"] == 1
    assert store.memories("L001", include_superseded=True) == []
    assert store.audit_entries("L001")[-1]["action"] == "erase"


def test_export_contains_history_but_not_escalation_detail(ltm):
    ltm.write("L001", cand("Mock 14 May", MemoryKind.GOAL, slot="exam_date"), NOW)
    ltm.write("L001", cand("Mock 21 May", MemoryKind.GOAL, slot="exam_date"), NOW)
    ltm.write("L001", cand("someone touched me at the bus stop"), NOW)
    data = ltm.export("L001")
    assert len(data["memories"]) == 2 and data["escalations_on_record"] == 1


@settings(max_examples=60, deadline=None)
@given(st.text(min_size=1, max_size=80))
def test_embeddings_are_unit_length_or_zero(text):
    v = embed(text)
    norm = float((v @ v) ** 0.5)
    assert norm == pytest.approx(1.0, abs=1e-5) or norm == 0.0
    if norm:
        assert cosine(v, v) == pytest.approx(1.0, abs=1e-5)


def tool_exchange(i):
    return [
        {"role": "user", "content": f"message {i} " + "x" * 400},
        {
            "role": "assistant",
            "content": [{"type": "tool_use", "id": f"t{i}", "name": "mark_answer", "input": {}}],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": f"t{i}",
                    "content": '{"question_id": "A1-1", "correct": false}',
                }
            ],
        },
        {"role": "assistant", "content": [{"type": "text", "text": "ok"}]},
    ]


def test_short_term_memory_folds_without_splitting_tool_pairs():
    stm = ShortTermMemory(budget_tokens=400, keep_exchanges=1)
    for i in range(4):
        for m in tool_exchange(i):
            stm.add(m)
    assert stm.maybe_fold()
    first = stm.messages[0]
    assert first["role"] == "user" and first["content"].startswith("Earlier in this session")
    assert "A1-1 answered wrong" in first["content"]
    ids_used = {
        b["id"]
        for m in stm.messages
        if isinstance(m["content"], list)
        for b in m["content"]
        if b.get("type") == "tool_use"
    }
    ids_answered = {
        b["tool_use_id"]
        for m in stm.messages
        if isinstance(m["content"], list)
        for b in m["content"]
        if b.get("type") == "tool_result"
    }
    assert ids_used == ids_answered == {"t3"}


def test_short_term_memory_leaves_small_conversations_alone():
    stm = ShortTermMemory(budget_tokens=10_000)
    for m in tool_exchange(0):
        stm.add(m)
    assert not stm.maybe_fold() and len(stm.messages) == 4
