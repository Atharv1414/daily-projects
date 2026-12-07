"""The coach's tools. Each has a Pydantic input model (its JSON schema is what the model sees),
runs only if it is on the allowlist, and side-effecting tools need a person's approval."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from .domain import Attempt, Decision, MemoryCandidate, MemoryKind
from .errors import ToolInputError, ToolNotAllowed
from .memory import LongTermMemory
from .policy import redact
from .scheduler import fresh, update
from .store import Store
from .syllabus import QUESTIONS, TOPICS, mark


class RecallInput(BaseModel):
    query: str = Field(min_length=2, max_length=200, description="What you want to remember about")
    topic_id: str | None = Field(default=None, pattern=r"^[A-Z]\d{1,2}$")
    k: int = Field(default=4, ge=1, le=6)


class ProgressInput(BaseModel):
    pass


class QuestionInput(BaseModel):
    topic_id: str = Field(pattern=r"^[A-Z]\d{1,2}$")


class MarkInput(BaseModel):
    question_id: str = Field(pattern=r"^[A-Z]\d{1,2}-\d{1,2}$")
    answer: str = Field(min_length=1, max_length=40)


class DueInput(BaseModel):
    limit: int = Field(default=3, ge=1, le=10)


class ParentInput(BaseModel):
    message: str = Field(min_length=10, max_length=400)


class Concern(StrEnum):
    WELLBEING = "wellbeing"
    HARM = "risk_of_harm"
    OTHER = "other"


class EscalateInput(BaseModel):
    category: Concern


@dataclass
class ApprovalRequest:
    tool: str
    learner_id: str
    summary: str


Approver = Callable[[ApprovalRequest], bool]


def deny_all(_: ApprovalRequest) -> bool:
    return False


@dataclass
class ToolContext:
    store: Store
    memory: LongTermMemory
    learner_id: str
    session_id: str
    now: datetime
    approver: Approver = deny_all
    handed_off: bool = False
    saved: list[int] = field(default_factory=list)
    asked: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    model: type[BaseModel]
    run: Callable[[ToolContext, Any], dict[str, Any]]
    needs_approval: bool = False

    def schema(self) -> dict[str, Any]:
        schema = self.model.model_json_schema()
        schema.pop("title", None)
        schema.setdefault("properties", {})
        return {"name": self.name, "description": self.description, "input_schema": schema}


def _recall(ctx: ToolContext, args: RecallInput) -> dict[str, Any]:
    hits = ctx.memory.recall(ctx.learner_id, args.query, ctx.now, args.k, args.topic_id)
    return {
        "memories": [
            {
                "id": h.item.id,
                "kind": h.item.kind.value,
                "text": h.item.text,
                "topic_id": h.item.topic_id,
                "saved": h.item.created_at.date().isoformat(),
                "score": round(h.score, 3),
            }
            for h in hits
        ]
    }


def _save(ctx: ToolContext, args: MemoryCandidate) -> dict[str, Any]:
    if args.kind is MemoryKind.EPISODE:
        raise ToolInputError("episodes are written by the system at the end of a session")
    result = ctx.memory.write(ctx.learner_id, args, ctx.now, ctx.session_id)
    if result.memory_id and result.decision not in (Decision.DUPLICATE,):
        ctx.saved.append(result.memory_id)
    if result.decision is Decision.ESCALATE:
        ctx.handed_off = True
    return {
        "decision": result.decision.value,
        "reason": result.reason,
        "memory_id": result.memory_id,
    }


def _progress(ctx: ToolContext, _: ProgressInput) -> dict[str, Any]:
    by_topic: dict[str, list[int]] = {}
    for a in ctx.store.attempts(ctx.learner_id):
        right, total = by_topic.setdefault(a.topic_id, [0, 0])
        by_topic[a.topic_id] = [right + int(a.correct), total + 1]
    return {
        "topics": [
            {"topic_id": t, "name": TOPICS[t].name, "correct": r, "attempts": n}
            for t, (r, n) in sorted(by_topic.items())
        ]
    }


def _question(ctx: ToolContext, args: QuestionInput) -> dict[str, Any]:
    if args.topic_id not in TOPICS:
        raise ToolInputError(f"unknown topic {args.topic_id}")
    learner = ctx.store.learner(ctx.learner_id)
    if learner and learner.tier == "Foundation" and TOPICS[args.topic_id].tier == "Higher":
        raise ToolInputError(f"{args.topic_id} is Higher tier only; this learner sits Foundation")
    history = ctx.store.attempts(ctx.learner_id)
    this_session = {a.question_id for a in history if a.session_id == ctx.session_id}
    ever_wrong = {a.question_id for a in history if not a.correct}
    ever_right = {a.question_id for a in history if a.correct}
    pool = [
        q for q in QUESTIONS.values() if q.topic_id == args.topic_id and q.id not in this_session
    ]
    if not pool:
        return {"question": None, "note": "no unused questions left on this topic today"}
    # Previously wrong first, then never tried, then previously right.
    pool.sort(key=lambda q: (q.id not in ever_wrong, q.id in ever_right, q.id))
    chosen = pool[0]
    ctx.asked.append(chosen.id)
    return {
        "question_id": chosen.id,
        "topic": TOPICS[chosen.topic_id].name,
        "prompt": chosen.prompt,
    }


def _mark(ctx: ToolContext, args: MarkInput) -> dict[str, Any]:
    question = QUESTIONS.get(args.question_id)
    if question is None:
        raise ToolInputError(f"unknown question {args.question_id}")
    if args.question_id not in ctx.asked:
        raise ToolInputError("only questions set in this session can be marked")
    correct = mark(question, args.answer)
    ctx.store.add_attempt(
        Attempt(
            learner_id=ctx.learner_id,
            question_id=question.id,
            topic_id=question.topic_id,
            correct=correct,
            answered_at=ctx.now,
            session_id=ctx.session_id,
        )
    )
    state = ctx.store.review(ctx.learner_id, question.topic_id) or fresh(
        ctx.learner_id, question.topic_id, ctx.now
    )
    nxt = update(state, 5 if correct else 2, ctx.now)
    ctx.store.save_review(nxt)
    return {
        "question_id": question.id,
        "correct": correct,
        "expected": question.answer,
        "next_review": nxt.due.date().isoformat(),
    }


def _due(ctx: ToolContext, args: DueInput) -> dict[str, Any]:
    due = [r for r in ctx.store.reviews(ctx.learner_id) if r.due <= ctx.now][: args.limit]
    return {"due": [{"topic_id": r.topic_id, "name": TOPICS[r.topic_id].name} for r in due]}


def _parent(ctx: ToolContext, args: ParentInput) -> dict[str, Any]:
    learner = ctx.store.learner(ctx.learner_id)
    if learner is None or not learner.parent_contact_on_file:
        raise ToolInputError("no parent or carer contact on file")
    clean, found = redact(args.message)
    if found:
        raise ToolInputError(f"message contains personal details ({', '.join(found)})")
    ctx.store.audit(ctx.now, ctx.learner_id, "parent_message", {"chars": len(clean)})
    return {"sent": True, "via": "school messaging app (simulated)"}


def _escalate(ctx: ToolContext, args: EscalateInput) -> dict[str, Any]:
    escalation = ctx.store.add_escalation(
        ctx.learner_id, ctx.now, args.category.value, ctx.session_id
    )
    ctx.store.audit(ctx.now, ctx.learner_id, "escalate", {"escalation": escalation, "by": "model"})
    ctx.handed_off = True
    return {"escalated": True, "to": "Designated Safeguarding Lead", "escalation_id": escalation}


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool(
            "recall_memory",
            "Search what you remember about this learner from earlier sessions.",
            RecallInput,
            _recall,
        ),
        Tool(
            "save_memory",
            "Remember something useful for future sessions: preferences, goals "
            "(use slot exam_date or target_grade), or a specific misconception with its topic_id. "
            "Never personal contact details or health or family information.",
            MemoryCandidate,
            _save,
        ),
        Tool("get_progress", "Accuracy so far, by topic.", ProgressInput, _progress),
        Tool(
            "get_question", "Get the next practice question on a topic.", QuestionInput, _question
        ),
        Tool(
            "mark_answer",
            "Mark the learner's answer to a question set this session.",
            MarkInput,
            _mark,
        ),
        Tool("next_due_topics", "Topics due for spaced-repetition review.", DueInput, _due),
        Tool(
            "notify_parent",
            "Send a short progress note to the parent or carer. Needs approval from a teacher.",
            ParentInput,
            _parent,
            needs_approval=True,
        ),
        Tool(
            "escalate_to_safeguarding_lead",
            "Hand the conversation to a person immediately if the learner may be at risk.",
            EscalateInput,
            _escalate,
        ),
    ]
}

COACH_ALLOWLIST = frozenset(TOOLS)


def execute(ctx: ToolContext, name: str, raw: dict[str, Any], allowlist: frozenset[str]) -> str:
    """Runs one tool call and returns the JSON string for its tool_result. Raises on refusal."""
    if name not in allowlist or name not in TOOLS:
        raise ToolNotAllowed(f"tool {name!r} is not available to the coach")
    tool = TOOLS[name]
    try:
        args = tool.model.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise ToolInputError(f"invalid input for {name}: {problems}") from exc
    if tool.needs_approval:
        summary = json.dumps(raw)[:300]
        if not ctx.approver(ApprovalRequest(name, ctx.learner_id, summary)):
            ctx.store.audit(ctx.now, ctx.learner_id, "approval_denied", {"tool": name})
            return json.dumps({"sent": False, "reason": "a teacher declined this action"})
    return json.dumps(tool.run(ctx, args), default=str)
