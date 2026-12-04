"""The evaluation questions, generated from the facts with known answers.

Dev and test use *different* question templates and date formats, so the refusal threshold tuned on dev is judged
on wording it has not seen. Test templates are written as a policyholder would talk, and some use words the
glossary does not know.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from .corpus import FACTS, VERSIONS, Fact

Split = Literal["dev", "test"]
QKind = Literal["dated", "undated", "out_of_scope", "before_cover"]


@dataclass(frozen=True)
class Question:
    text: str
    kind: QKind
    split: Split
    fact: str | None = None
    loss_date: date | None = None
    version: str | None = None

    def expected_value(self) -> str | None:
        fact = FACT_BY_KEY.get(self.fact or "")
        return fact.value_for(self.version) if fact and self.version else None


FACT_BY_KEY = {f.key: f for f in FACTS}

TEMPLATES: dict[str, dict[Split, tuple[str, ...]]] = {
    "eow_excess": {
        "dev": (
            "What is the excess for escape of water claims for a loss {d}?",
            "Escape of water {d}: what excess applies?",
        ),
        "test": (
            "A pipe under my sink split {d}. How much do I have to pay towards the claim myself?",
            "Water came through the kitchen ceiling from the bathroom {d}. What's my excess?",
        ),
    },
    "standard_excess": {
        "dev": (
            "What is the standard excess for a claim {d}?",
            "What standard excess applies to each claim {d}?",
        ),
        "test": (
            "Someone smashed my window {d}. What's the normal excess I pay?",
            "If I claim for fire damage {d}, what's the usual excess per claim?",
        ),
    },
    "subsidence_excess": {
        "dev": (
            "What is the excess for subsidence claims {d}?",
            "Subsidence, heave or landslip {d}: what is the excess?",
        ),
        "test": (
            "Big cracks appeared in the walls {d} and the surveyor thinks the house is moving. What excess applies?",
            "The ground under the extension shifted {d}. How much would I pay towards a subsidence claim?",
        ),
    },
    "unoccupancy_days": {
        "dev": (
            "How many days can the home be unoccupied before cover is restricted {d}?",
            "What is the unoccupancy limit in days {d}?",
        ),
        "test": (
            "We were abroad for a long time and the house was empty {d}. How long can it be left before theft cover stops?",
            "My mum moved into a care home {d} and her house is vacant. How many days until the cover is cut back?",
        ),
    },
    "contents_limit": {
        "dev": (
            "What is the most you will pay for contents in the home {d}?",
            "What is the contents limit for any one claim {d}?",
        ),
        "test": (
            "Everything in our living room was ruined in a fire {d}. What's the maximum for our belongings?",
            "What's the most I can get back for all my stuff in the house after a claim {d}?",
        ),
    },
    "single_article": {
        "dev": (
            "What is the single article limit {d}?",
            "What is the most you will pay for any one item {d}?",
        ),
        "test": (
            "My engagement ring was stolen {d} and it isn't listed on the schedule. What's the most I'll get?",
            "A painting worth a lot got damaged {d}. What's the cap for one thing on its own?",
        ),
    },
    "trace_access": {
        "dev": (
            "What is the trace and access limit {d}?",
            "How much will you pay for trace and access for one claim {d}?",
        ),
        "test": (
            "A leak somewhere under the floor {d} meant lifting tiles to find it. How much will you pay for finding the leak?",
            "The plumber had to open up a wall to find hidden water damage {d}. What's the limit for that?",
        ),
    },
    "storm_wind": {
        "dev": (
            "What wind speed counts as a storm {d}?",
            "What is the minimum wind speed in the storm definition {d}?",
        ),
        "test": (
            "Strong gusts blew tiles off my roof {d}. How fast does the wind need to be for it to count?",
            "It was very windy {d} and my roof was damaged. What's the wind threshold?",
        ),
    },
    "alt_accommodation": {
        "dev": (
            "What is the limit for alternative accommodation {d}?",
            "How much will you pay for alternative accommodation for one claim {d}?",
        ),
        "test": (
            "Our house flooded {d} and we had to move into a rented flat while it dried out. What's the maximum you'll pay for that?",
            "We had to stay in a hotel after the fire {d}. What's the most you cover?",
        ),
    },
    "claim_notice": {
        "dev": (
            "How soon must I tell you about a claim {d}?",
            "Within how many days must a claim be reported {d}?",
        ),
        "test": (
            "I found the damage {d}. What's the deadline to let the insurer know?",
            "How long do I have to get in touch about a loss I discovered {d}?",
        ),
    },
    "freezer_limit": {
        "dev": (
            "What is the limit for freezer contents {d}?",
            "How much will you pay for food spoiled in the freezer {d}?",
        ),
        "test": (
            "There was a power cut {d} and everything in the chest freezer defrosted. How much can I claim?",
            "My freezer broke down {d} and the food went off. What's the most you pay?",
        ),
    },
    "bicycle_limit": {
        "dev": (
            "What is the most you will pay for any one bicycle {d}?",
            "What is the bicycle limit {d}?",
        ),
        "test": (
            "My son's bike was stolen from outside school {d}. What's the maximum payout?",
            "Someone took my e-bike from the shed {d}. How much will I get?",
        ),
    },
    "garden_limit": {
        "dev": (
            "What is the most you will pay for gardens for one claim {d}?",
            "What is the garden limit {d}?",
        ),
        "test": (
            "Vandals wrecked my flower beds and shrubs {d}. What's the most you'll pay?",
            "A car crashed through the hedge into my lawn {d}. What's the cap on garden damage?",
        ),
    },
}

OUT_OF_SCOPE: dict[Split, tuple[str, ...]] = {
    "dev": (
        "Does the policy include car breakdown recovery?",
        "Are vet bills for my dog covered?",
        "Will you pay if my flight is cancelled?",
        "Is there legal expenses cover for an employment dispute?",
        "What is the life insurance payout?",
        "Does it cover my mortgage payments if I lose my job?",
        "Is my caravan insured when it's on a campsite in France?",
        "Are dental treatments covered?",
    ),
    "test": (
        "Does this cover private medical treatment?",
        "Will it pay out if my wedding is cancelled?",
        "Am I insured to drive my friend's car?",
        "Does the policy pay for my cat's operation?",
        "Can I claim for a delayed train to a concert?",
        "Is my small business stock covered at a market stall?",
        "Does it cover me for skiing injuries abroad?",
        "Will you pay my gym membership if I'm injured?",
    ),
}

DATE_FORMATS: dict[Split, tuple[str, ...]] = {
    "dev": ("on {day} {month} {year}", "on {iso}"),
    "test": ("on {dd}/{mm}/{year}", "in {month} {year}", "on {month} {day}, {year}"),
}


def _format(day: date, fmt: str) -> str:
    return fmt.format(
        day=day.day,
        month=day.strftime("%B"),
        year=day.year,
        iso=day.isoformat(),
        dd=f"{day.day:02d}",
        mm=f"{day.month:02d}",
    )


def _dates(rng: random.Random, n: int) -> list[tuple[date, str]]:
    out = []
    for v in VERSIONS:
        end = v.effective_to or date(2026, 11, 30)
        span = (end - v.effective_from).days
        for _ in range(n):
            d = v.effective_from + timedelta(days=rng.randint(0, span))
            out.append((d, v.code))
    return out


def build_questions(seed: int = 7, dates_per_version: int = 2) -> list[Question]:
    rng = random.Random(seed)
    questions: list[Question] = []
    for fact in FACTS:
        for split, templates in TEMPLATES[fact.key].items():
            for template in templates:
                for d, code in _dates(rng, dates_per_version):
                    fmt = rng.choice(DATE_FORMATS[split])
                    if "{month} {year}" in fmt and fmt.startswith("in") and d.day in (1, 2):
                        fmt = DATE_FORMATS[split][0]
                    questions.append(
                        Question(
                            template.format(d=_format(d, fmt)), "dated", split, fact.key, d, code
                        )
                    )
                questions.append(Question(_undated(template), "undated", split, fact.key))
        early = date(2022, rng.randint(1, 12), rng.randint(1, 28))
        for split, templates in TEMPLATES[fact.key].items():
            questions.append(
                Question(
                    templates[0].format(d=_format(early, DATE_FORMATS[split][0])),
                    "before_cover",
                    split,
                    fact.key,
                    early,
                )
            )
    for split, texts in OUT_OF_SCOPE.items():
        questions += [Question(t, "out_of_scope", split) for t in texts]
    return questions


def _undated(template: str) -> str:
    return template.replace(" {d}", "").replace("{d} ", "").replace("{d}", "")


def facts_that_vary() -> set[str]:
    return {f.key for f in FACTS if f.varies}


__all__ = ["Question", "build_questions", "Fact"]
