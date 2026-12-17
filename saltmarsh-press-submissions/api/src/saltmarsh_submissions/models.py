"""Request bodies. Pydantic does the first line of validation; the services do the rest."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .rubric import CRITERIA

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_OPENING_WORDS = 150
MAX_OPENING_WORDS = 3000
MIN_PITCH_WORDS = 15
MAX_PITCH_WORDS = 300


def word_count(text: str) -> int:
    return len(re.findall(r"[\w'’-]+", text))


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SubmissionIn(Strict):
    window: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=120)
    genre: str = Field(min_length=1, max_length=40)
    words: int = Field(ge=40_000, le=180_000, description="Length of the finished manuscript")
    pitch: str = Field(min_length=1, max_length=2500)
    opening: str = Field(min_length=1, max_length=25_000)
    author_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=120)
    consent: bool

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        if not EMAIL.match(v):
            raise ValueError("Enter an email address like name@example.com")
        return v.lower()

    @field_validator("pitch")
    @classmethod
    def _pitch(cls, v: str) -> str:
        n = word_count(v)
        if n < MIN_PITCH_WORDS:
            raise ValueError(f"Tell us a little more: at least {MIN_PITCH_WORDS} words")
        if n > MAX_PITCH_WORDS:
            raise ValueError(f"Keep the pitch to {MAX_PITCH_WORDS} words (it has {n})")
        return v

    @field_validator("opening")
    @classmethod
    def _opening(cls, v: str) -> str:
        n = word_count(v)
        if n < MIN_OPENING_WORDS:
            raise ValueError(f"Send at least {MIN_OPENING_WORDS} words of your opening")
        if n > MAX_OPENING_WORDS:
            raise ValueError(f"Send no more than {MAX_OPENING_WORDS} words (this is {n})")
        return v

    @field_validator("consent")
    @classmethod
    def _consent(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Please confirm the work is yours and unpublished")
        return v


class ReadIn(Strict):
    scores: dict[str, int]
    note: str = Field(default="", max_length=800)

    @field_validator("scores")
    @classmethod
    def _known(cls, v: dict[str, int]) -> dict[str, int]:
        missing = set(CRITERIA) - set(v)
        if missing:
            raise ValueError("Score every criterion: " + ", ".join(sorted(missing)))
        return v


class DecisionIn(Strict):
    decision: Literal["full_requested", "declined", "accepted"]
    note: str = Field(default="", max_length=800)


class StatusIn(Strict):
    ref: str = Field(min_length=4, max_length=20)
    token: str = Field(min_length=4, max_length=20)
