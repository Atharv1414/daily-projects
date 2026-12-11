"""The non-learned baseline: keyword rules written from the training phrasings, then the policy template.
This is what many teams ship first, so every model has to beat it."""

from __future__ import annotations

import random

from .data import Report, clean_reply
from .policy import ISSUES

# Keywords a developer would pick out of the training messages, most specific first.
KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("gas_smell", ("smell of gas", "smell gas", "smells of gas")),
    ("sparking_socket", ("sparking", "sparked", "sparks")),
    ("flooding", ("burst", "flooding", "pouring")),
    ("no_hot_water", ("hot water", "only run cold")),
    ("no_heating", ("heating", "radiators")),
    ("front_door_lock", ("front door",)),
    ("broken_window", ("window",)),
    ("damp_mould", ("mould", "damp")),
    ("toilet", ("toilet",)),
    ("leaking_tap", ("tap",)),
    ("blocked_sink", ("sink",)),
    ("cupboard_door", ("cupboard",)),
]


def classify(text: str) -> str | None:
    for issue, words in KEYWORDS:
        if any(w in text for w in words):
            return issue
    return None


def rules_reply(report: Report, seed: int = 0) -> str:
    """Keyword match → policy template. When nothing matches, a cautious generic reply that logs the
    report as routine (and so fails the tier check whenever the real issue is more serious)."""
    rng = random.Random(f"{seed}-{report.id}")
    issue = classify(report.text)
    if issue is None:
        guess = Report(
            report.id, "cupboard_door", report.month, report.tone, report.name, report.text
        )
        return clean_reply(guess, rng).replace(ISSUES["cupboard_door"].phrase, "this repair")
    matched = Report(report.id, issue, report.month, report.tone, report.name, report.text)
    return clean_reply(matched, rng)
