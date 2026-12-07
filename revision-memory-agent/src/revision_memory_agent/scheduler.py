"""SM-2 spaced repetition, the algorithm behind most flashcard apps, applied per topic."""

from __future__ import annotations

from datetime import datetime, timedelta

from .domain import ReviewState


def quality(correct: int, total: int) -> int:
    """Map a topic score in a session to the SM-2 0-5 quality scale."""
    if total <= 0:
        raise ValueError("total must be positive")
    share = correct / total
    if share == 1:
        return 5
    if share >= 0.75:
        return 4
    if share >= 0.5:
        return 3
    if share > 0:
        return 2
    return 1


def update(state: ReviewState, q: int, now: datetime) -> ReviewState:
    if not 0 <= q <= 5:
        raise ValueError("quality must be 0-5")
    easiness = max(1.3, state.easiness + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    if q < 3:
        repetitions, interval = 0, 1
    else:
        repetitions = state.repetitions + 1
        if repetitions == 1:
            interval = 1
        elif repetitions == 2:
            interval = 6
        else:
            interval = round(state.interval_days * easiness)
    return state.model_copy(
        update={
            "easiness": round(easiness, 3),
            "repetitions": repetitions,
            "interval_days": interval,
            "due": now + timedelta(days=interval),
        }
    )


def fresh(learner_id: str, topic_id: str, now: datetime) -> ReviewState:
    return ReviewState(learner_id=learner_id, topic_id=topic_id, due=now)
