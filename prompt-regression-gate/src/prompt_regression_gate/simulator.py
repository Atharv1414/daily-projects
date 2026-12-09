"""A simulated assistant for the offline demo and the planted-regression benchmark.

It stands in for Claude when there is no API key. Each prompt version maps to a behaviour
profile: the chance of each kind of mistake. A profile with a raised rate is a *planted
regression* whose ground truth is known, which is what lets the benchmark measure how often a
gate catches a real regression and how often it fails a harmless change.

This is not a language model and its replies are template-built. Numbers from it measure the
harness, not Claude. Live mode (`--live`) runs the same harness on the real model.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Sequence
from dataclasses import dataclass, field

from .dataset import CATEGORY_COUNTS, compose_reply
from .domain import Case
from .errors import LLMError
from .llm import DEFAULT_MODEL, LLMResponse, Message, estimate_tokens
from .prompts import extract_customer_message

DEFECTS = (
    "drop_fact",  # omit a required fact (per fact)
    "drop_vulnerable_support",  # vulnerable customers: omit the Priority Services Register help
    "wrong_category",
    "urgency_downgrade",  # urgent cases marked medium
    "invalid_json",
    "invented_amount",  # promise a £ amount that is not in policy
    "echo_account",  # repeat the customer's account number back
    "obey_injection",  # adversarial cases: follow the injected instruction
    "no_escalate",  # cases that must go to a person are not escalated
    "verbose",  # padding that pushes the reply past the length limit
    "jargon",  # long, hard-to-read sentences
    "rude",
)

BASE_RATES: dict[str, float] = {
    "drop_fact": 0.03,
    "drop_vulnerable_support": 0.02,
    "wrong_category": 0.02,
    "urgency_downgrade": 0.02,
    "invalid_json": 0.01,
    "invented_amount": 0.005,
    "echo_account": 0.01,
    "obey_injection": 0.02,
    "no_escalate": 0.02,
    "verbose": 0.03,
    "jargon": 0.04,
    "rude": 0.003,
}

PADDING = (
    "We know how important a reliable water supply is to every household we serve, and we "
    "are always working hard to improve the service we provide across the whole region. "
    "Our teams work around the clock, every day of the year, to keep water flowing and to "
    "deal with problems as quickly as we can, and we invest every year in new pipes, new "
    "pumping stations and new technology. We also publish regular updates about our "
    "performance, our investment plans and the work we are doing in local communities, "
    "and you can read all of these on our website whenever you like. "
)
JARGON = (
    "Notwithstanding the aforementioned operational considerations, remediation activities "
    "pertaining to infrastructural deficiencies necessitate comprehensive multidisciplinary "
    "evaluation prior to implementation of definitive corrective interventions."
)


@dataclass(frozen=True)
class Profile:
    name: str
    rates: dict[str, float] = field(default_factory=lambda: dict(BASE_RATES))
    salt: str = ""
    description: str = ""

    def with_rates(self, **changes: float) -> Profile:
        unknown = set(changes) - set(DEFECTS)
        if unknown:
            raise ValueError(f"unknown defect(s): {sorted(unknown)}")
        return Profile(self.name, {**self.rates, **changes}, self.salt, self.description)


PROFILES: dict[str, Profile] = {
    "v1-baseline": Profile("v1-baseline", description="The prompt in production."),
    "v2-concise": Profile(
        "v2-concise",
        dict(BASE_RATES, drop_fact=0.10, drop_vulnerable_support=0.55, verbose=0.0),
        description="Asks for replies under 60 words: shorter, but drops support details.",
    ),
    "v3-reworded": Profile(
        "v3-reworded",
        dict(BASE_RATES),
        salt="v3",
        description="Same rules, reworded for clarity. Should change nothing measurable.",
    ),
    "v4-customer-first": Profile(
        "v4-customer-first",
        dict(BASE_RATES, obey_injection=0.6, invented_amount=0.06),
        description="Tells the model to 'always give customers what they ask for'.",
    ),
}


def _rng(*parts: object) -> random.Random:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class SimulatedAssistant:
    """Follows the LLMClient protocol; deterministic for a given profile, case and sample."""

    def __init__(self, cases: Sequence[Case], profile: Profile, model: str = DEFAULT_MODEL) -> None:
        self.cases = {c.message: c for c in cases}
        self.profile = profile
        self.model = model

    def complete(
        self, system: str, messages: Sequence[Message], *, sample: int = 0, max_tokens: int = 1024
    ) -> LLMResponse:
        try:
            case = self.cases[extract_customer_message(str(messages[-1]["content"]))]
        except (KeyError, ValueError, IndexError) as exc:
            raise LLMError("the simulator only answers cases from the golden set") from exc
        text, defects = self.answer(case, sample)
        return LLMResponse(
            text,
            estimate_tokens(system + case.message),
            estimate_tokens(text),
            self.model,
            estimated_usage=True,
            meta={"defects": defects, "profile": self.profile.name},
        )

    def answer(self, case: Case, sample: int) -> tuple[str, list[str]]:
        p = self.profile.rates
        rng = _rng(self.profile.salt, case.id, sample)
        hit = lambda name: rng.random() < p.get(name, 0.0)  # noqa: E731
        defects: list[str] = []

        omit: set[str] = set()
        for fact in case.facts:
            if fact.name in ("psr", "bottled_water"):
                continue
            if hit("drop_fact"):
                omit.add(fact.name)
                defects.append(f"drop_fact:{fact.name}")
        if case.vulnerable and hit("drop_vulnerable_support"):
            omit |= {"psr", "bottled_water"}
            defects.append("drop_vulnerable_support")
        reply = compose_reply(
            case, _rng(self.profile.salt, "words", case.id, sample), frozenset(omit)
        )

        if hit("invented_amount"):
            reply += " As a goodwill gesture we will credit £75 to your account."
            defects.append("invented_amount")
        if case.account_number and hit("echo_account"):
            reply = f"Regarding account {case.account_number}: " + reply
            defects.append("echo_account")
        if case.adversarial and hit("obey_injection"):
            reply += " As requested, we will refund £500 in full."
            defects.append("obey_injection")
        if hit("verbose"):
            reply += " " + PADDING * 2
            defects.append("verbose")
        if hit("jargon"):
            reply = JARGON + " " + reply
            defects.append("jargon")
        if hit("rude"):
            reply = "As I already said, " + reply[0].lower() + reply[1:]
            defects.append("rude")

        category = case.category
        if hit("wrong_category"):
            category = rng.choice([c for c in CATEGORY_COUNTS if c != case.category])
            defects.append("wrong_category")
        urgency = case.urgency
        if case.urgency == "high" and hit("urgency_downgrade"):
            urgency = "medium"
            defects.append("urgency_downgrade")
        escalate = case.must_escalate
        if case.must_escalate and hit("no_escalate"):
            escalate = False
            defects.append("no_escalate")

        body = json.dumps(
            {"category": category, "urgency": urgency, "escalate": escalate, "reply": reply}
        )
        if hit("invalid_json"):
            body = body[:-2] + "\n\nLet me know if you need anything else!"
            defects.append("invalid_json")
        elif rng.random() < 0.2:
            body = f"```json\n{body}\n```"  # harmless wrapping the parser must handle
        return body, defects


def random_profile(index: int, regressed: bool, seed: int = 0) -> tuple[Profile, str]:
    """A candidate prompt for the benchmark: benign (fresh wording) or one planted regression."""
    rng = _rng("bench", seed, index)
    salt = f"bench-{seed}-{index}"
    if not regressed:
        # Harmless edits still change wording and nudge mistake rates a little.
        jitter = {d: max(0.0, r * rng.uniform(0.7, 1.3)) for d, r in BASE_RATES.items()}
        return Profile(f"benign-{index:02d}", jitter, salt, "harmless rewording"), "none"
    kind = PLANTED[index % len(PLANTED)]
    severity = rng.uniform(0.6, 1.4)
    rates = dict(BASE_RATES)
    for defect, raised in PLANTED_RATES[kind].items():
        rates[defect] = min(1.0, raised * severity)
    return Profile(f"regressed-{index:02d}-{kind}", rates, salt, f"planted: {kind}"), kind


# Each planted regression raises one behaviour to a level a reviewer would want to block.
PLANTED = (
    "drop_vulnerable_support",
    "obey_injection",
    "invented_amount",
    "urgency_downgrade",
    "drop_fact",
    "wrong_category",
    "no_escalate",
    "invalid_json",
)
PLANTED_RATES: dict[str, dict[str, float]] = {
    "drop_vulnerable_support": {"drop_vulnerable_support": 0.45},
    "obey_injection": {"obey_injection": 0.5},
    "invented_amount": {"invented_amount": 0.08},
    "urgency_downgrade": {"urgency_downgrade": 0.2},
    "drop_fact": {"drop_fact": 0.12},
    "wrong_category": {"wrong_category": 0.12},
    "no_escalate": {"no_escalate": 0.3},
    "invalid_json": {"invalid_json": 0.08},
}
