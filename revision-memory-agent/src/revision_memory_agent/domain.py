"""Domain models. Anything that crosses a boundary (tool input, stored memory) is Pydantic."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class MemoryKind(StrEnum):
    PREFERENCE = "preference"  # how the learner likes to be taught
    GOAL = "goal"  # exam dates, target grades
    MISCONCEPTION = "misconception"  # a specific wrong idea to correct
    FACT = "fact"  # anything else worth knowing about their studying
    EPISODE = "episode"  # a consolidated summary of one session


class Decision(StrEnum):
    STORE = "store"
    STORE_REDACTED = "store_redacted"
    SUPERSEDE = "supersede"
    DUPLICATE = "duplicate"
    REJECT_LOW_VALUE = "reject_low_value"
    REJECT_SENSITIVE = "reject_sensitive"
    ESCALATE = "escalate"


class MemoryCandidate(BaseModel):
    """What the model proposes to remember (the input schema of the save_memory tool)."""

    kind: MemoryKind
    text: str = Field(min_length=3, max_length=280)
    slot: str | None = Field(
        default=None,
        pattern=r"^[a-z_]{3,40}$",
        description="Single-valued key such as exam_date or target_grade; new value replaces old",
    )
    topic_id: str | None = Field(default=None, pattern=r"^[A-Z]\d{1,2}$")
    importance: float = Field(default=0.5, ge=0.0, le=1.0)

    @field_validator("text")
    @classmethod
    def strip(cls, value: str) -> str:
        return " ".join(value.split())


class MemoryItem(BaseModel):
    id: int
    learner_id: str
    kind: MemoryKind
    text: str
    slot: str | None = None
    topic_id: str | None = None
    importance: float
    created_at: datetime
    last_used_at: datetime | None = None
    use_count: int = 0
    superseded_by: int | None = None
    session_id: str | None = None

    @property
    def active(self) -> bool:
        return self.superseded_by is None


class Learner(BaseModel):
    id: str = Field(pattern=r"^L\d{3}$")
    display_name: str
    year_group: int = Field(ge=9, le=13)
    tier: str = Field(pattern=r"^(Foundation|Higher)$")
    parent_contact_on_file: bool = True


class Attempt(BaseModel):
    learner_id: str
    question_id: str
    topic_id: str
    correct: bool
    answered_at: datetime
    session_id: str


class ReviewState(BaseModel):
    """SM-2 spaced-repetition state for one learner and topic."""

    learner_id: str
    topic_id: str
    easiness: float = 2.5
    interval_days: int = 0
    repetitions: int = 0
    due: datetime
