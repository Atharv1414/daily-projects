"""The reading rubric and what two or three reads add up to. Pure functions, no database."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean

CRITERIA: dict[str, str] = {
    "voice": "Does the writing sound like someone, from the first line?",
    "premise": "Is there a question here a reader will want answered?",
    "prose": "Is it clean, precise and free of padding?",
    "fit": "Does it belong on our list: place, nature, the edges of things?",
}
LOW, HIGH = 1, 5
MAX_TOTAL = HIGH * len(CRITERIA)


def total(scores: dict[str, int]) -> int:
    return sum(scores[c] for c in CRITERIA)


def validate_scores(scores: dict[str, int]) -> list[dict]:
    """Problems with a rubric, as field-level details (empty when valid)."""
    problems: list[dict] = []
    for criterion in CRITERIA:
        value = scores.get(criterion)
        if not isinstance(value, int) or isinstance(value, bool):
            problems.append({"field": criterion, "message": "Give a whole-number score."})
        elif not LOW <= value <= HIGH:
            problems.append({"field": criterion, "message": f"Score from {LOW} to {HIGH}."})
    for extra in set(scores) - set(CRITERIA):
        problems.append({"field": extra, "message": "Not part of the rubric."})
    return problems


@dataclass(frozen=True)
class Outcome:
    """Where a manuscript goes after a read."""

    status: str  # reading | tiebreak | editor
    consensus: float | None
    recommended: bool | None


def after_read(totals: list[int], *, disagreement: int, threshold: float) -> Outcome:
    """One read: keep reading. Two reads close together: to the editor with their mean.
    Two far apart: a third read decides, and the consensus is the median of three, so one
    outlier can't carry it."""
    if len(totals) < 2:
        return Outcome("reading", None, None)
    if len(totals) == 2:
        if abs(totals[0] - totals[1]) >= disagreement:
            return Outcome("tiebreak", None, None)
        consensus = mean(totals)
    else:
        consensus = float(sorted(totals[:3])[1])
    return Outcome("editor", round(consensus, 2), consensus >= threshold)
