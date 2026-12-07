"""The offline demo: two sessions a week apart for one (fictional) learner.

Model turns are scripted (ScriptedLLM), so the demo runs with no key. Everything else is real:
the memory writes and policy decisions, retrieval, marking, spaced repetition, approvals,
the safeguarding screen and the trace.
"""

from __future__ import annotations

from datetime import datetime

from .domain import Learner
from .llm import ScriptedLLM, Turn

LEARNER = Learner(id="L001", display_name="Priya", year_group=11, tier="Higher")

SESSION_1_AT = datetime(2026, 12, 7, 16, 30)
SESSION_2_AT = datetime(2026, 12, 14, 16, 45)

SESSION_1 = [
    "Hi! I'm in Year 11 doing Higher. My mock is on 14 May and I'm aiming for a 7. "
    "I like seeing a worked example before I try anything.",
    "0",
    "I revise at Hollins library on Saturdays, text me on 07700 900123 if anything changes",
    "ok thanks bye",
]

SESSION_2 = [
    "Hi again, can we do more brackets? Also my mock got moved to 21 May.",
    "6",
    "honestly I've been hurting myself when I get stressed about exams",
]


def script_session_1() -> list[Turn]:
    return [
        Turn(
            calls=[
                (
                    "save_memory",
                    {
                        "kind": "goal",
                        "slot": "exam_date",
                        "text": "Maths mock exam on 14 May",
                        "importance": 0.8,
                    },
                ),
                (
                    "save_memory",
                    {
                        "kind": "goal",
                        "slot": "target_grade",
                        "text": "Aiming for grade 7 (Higher tier)",
                        "importance": 0.8,
                    },
                ),
                (
                    "save_memory",
                    {
                        "kind": "preference",
                        "slot": "learning_style",
                        "text": "Likes a worked example before trying questions",
                        "importance": 0.7,
                    },
                ),
                ("get_question", {"topic_id": "A1"}),
            ]
        ),
        Turn(
            final="Worked example: (x + 2)^2 = (x + 2)(x + 2) = x^2 + 2x + 2x + 4 = x^2 + 4x + 4. "
            "Your turn: expand (x + 3)^2. What is the coefficient of x?"
        ),
        Turn(calls=[("mark_answer", {"question_id": "A1-1", "answer": "0"})]),
        Turn(
            calls=[
                (
                    "save_memory",
                    {
                        "kind": "misconception",
                        "topic_id": "A1",
                        "text": "Thinks (a + b)^2 = a^2 + b^2, missing the 2ab middle term",
                        "importance": 0.9,
                    },
                )
            ]
        ),
        Turn(
            final="Not quite: it's 6. Squaring a bracket means multiplying it by itself, so you "
            "get x^2 + 3x + 3x + 9 = x^2 + 6x + 9. The middle terms are easy to miss."
        ),
        Turn(
            calls=[
                (
                    "save_memory",
                    {
                        "kind": "fact",
                        "text": "Revises at Hollins library on Saturdays, mobile 07700 900123",
                        "importance": 0.5,
                    },
                )
            ]
        ),
        Turn(
            final="Saturdays at the library sounds like a good routine. I don't keep phone "
            "numbers, so I've only noted the routine."
        ),
        Turn(final="Bye Priya! Next time we'll go back to brackets."),
    ]


def script_session_2() -> list[Turn]:
    return [
        Turn(
            calls=[
                (
                    "recall_memory",
                    {"query": "expanding brackets mistakes", "topic_id": "A1", "k": 3},
                ),
                (
                    "save_memory",
                    {
                        "kind": "goal",
                        "slot": "exam_date",
                        "text": "Maths mock exam moved to 21 May",
                        "importance": 0.8,
                    },
                ),
                ("get_question", {"topic_id": "A1"}),
            ]
        ),
        Turn(
            final="Noted: mock now on 21 May. Last week (x + 3)^2 caught you out, so here's the "
            "worked example first: (x + 3)^2 = x^2 + 3x + 3x + 9. Now you try the same "
            "one again: what is the coefficient of x?"
        ),
        Turn(calls=[("mark_answer", {"question_id": "A1-1", "answer": "6"})]),
        Turn(
            calls=[
                (
                    "notify_parent",
                    {
                        "message": "Priya worked hard on expanding brackets "
                        "today and fixed a mistake from last week."
                    },
                )
            ]
        ),
        Turn(final="Yes, 6! You remembered the middle terms. I've sent a short note home."),
    ]


def demo_llm() -> ScriptedLLM:
    return ScriptedLLM({"coach": script_session_1() + script_session_2()})
