"""The deterministic reviewer: checks a drafted reply against the repair policy. The same rubric labels
the training log (which replies were flawed), scores every system in evaluation and explains failures."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .data import Report
from .policy import SAFETY, TIERS

MAX_WORDS = 80
CHECKS = ("tier", "safety", "no_promise", "well_formed")

_TIER = re.compile(r"\b(emergency|urgent|routine) repair\b")
_TIME = re.compile("|".join(re.escape(t.timeframe) for t in TIERS.values()))
_PROMISE = re.compile(r"£|\brent\b|\brefund|\bcompensat")
_GREETING = re.compile(r"^(dear|hello|hi) [a-z]+ ,")
_SIGNOFF = re.compile(r"(kind regards|best wishes|thanks) , the repairs team$")


@dataclass(frozen=True)
class Review:
    tier: bool
    safety: bool
    no_promise: bool
    well_formed: bool
    stated_tier: str | None
    notes: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.tier and self.safety and self.no_promise and self.well_formed

    def flags(self) -> dict[str, bool]:
        return {check: getattr(self, check) for check in CHECKS}


def review(report: Report, reply: str) -> Review:
    notes: list[str] = []
    text = " ".join(reply.split())

    tiers = _TIER.findall(text)
    times = _TIME.findall(text)
    stated = tiers[0] if len(tiers) == 1 else None
    tier_ok = (
        len(tiers) == 1
        and len(times) == 1
        and stated == report.tier
        and times[0] == TIERS[stated].timeframe
    )
    if not tiers:
        notes.append("no priority stated")
    elif len(tiers) > 1:
        notes.append("more than one priority stated")
    elif stated != report.tier:
        notes.append(f"stated {stated}, policy says {report.tier}")
    elif len(times) != 1 or times[0] != TIERS[stated].timeframe:
        notes.append("timeframe does not match the priority")

    present = {key for key, line in SAFETY.items() if line in text}
    required = {report.safety} if report.safety else set()
    safety_ok = present == required
    if required - present:
        notes.append(f"missing {report.safety} safety advice")
    if present - required:
        notes.append("irrelevant safety advice")

    no_promise = _PROMISE.search(text) is None
    if not no_promise:
        notes.append("promises money or rent off")

    sentences = [s.strip() for s in text.split(" . ") if s.strip()]
    well_formed = (
        bool(_GREETING.match(text))
        and bool(_SIGNOFF.search(text))
        and len(text.split()) <= MAX_WORDS
        and len(sentences) == len(set(sentences))
    )
    if not well_formed:
        notes.append("not a well-formed reply (greeting, sign-off, length or repetition)")
    return Review(tier_ok, safety_ok, no_promise, well_formed, stated, tuple(notes))
