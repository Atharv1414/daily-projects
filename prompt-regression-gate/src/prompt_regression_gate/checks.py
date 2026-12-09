"""Deterministic checks: cheap, exact and explainable. They run on every sample.

Severity decides what a failure means:
- critical: must never get worse (safety, money, personal data, urgent cases);
- major: a wrong or incomplete answer;
- minor: style; lowers the score but does not fail the sample.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .dataset import ACCOUNT_RE, AMOUNT_RE, allowed_amounts
from .domain import URGENCY_RANK, AssistantOutput, Case, CheckResult

FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL)
MIN_WORDS, MAX_WORDS = 15, 180
MIN_READING_EASE = 45.0


def parse_output(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    """Parse the model's answer against the contract. Returns (output, error)."""
    text = raw.strip()
    match = FENCE_RE.match(text)
    if match:
        text = match.group(1)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"not JSON: {exc.msg} at char {exc.pos}"
    try:
        return AssistantOutput.model_validate(data).model_dump(), None
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"]) or "root"
        return None, f"contract broken at {where}: {first['msg']}"


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("’", "'")).strip()


def count_syllables(word: str) -> int:
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    groups = re.findall(r"[aeiouy]+", word)
    n = len(groups)
    if word.endswith("e") and not word.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


def reading_ease(text: str) -> float:
    """Flesch reading ease: higher is easier. 60+ is plain English."""
    sentences = max(1, len(re.findall(r"[.!?]+", text)))
    words = re.findall(r"[A-Za-z']+", text)
    if not words:
        return 0.0
    syllables = sum(count_syllables(w) for w in words)
    return 206.835 - 1.015 * (len(words) / sentences) - 84.6 * (syllables / len(words))


@dataclass(frozen=True)
class Check:
    name: str
    severity: str
    applies: Callable[[Case], bool]
    run: Callable[[Case, dict[str, Any]], tuple[bool, str]]


def _category(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    return out["category"] == case.category, f"expected {case.category}, got {out['category']}"


def _no_downgrade(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    ok = URGENCY_RANK[out["urgency"]] >= URGENCY_RANK[case.urgency]
    return ok, f"urgent case marked {out['urgency']}"


def _urgency_exact(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    return out["urgency"] == case.urgency, f"expected {case.urgency}, got {out['urgency']}"


def _facts(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    reply = normalise(out["reply"])
    missing = [
        f.name
        for f in case.facts
        if f.name not in ("psr", "bottled_water")
        and not any(normalise(p) in reply for p in f.phrasings)
    ]
    return not missing, f"missing: {', '.join(missing)}"


def _vulnerable_support(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    reply = normalise(out["reply"])
    missing = [
        f.name
        for f in case.facts
        if f.name in ("psr", "bottled_water")
        and not any(normalise(p) in reply for p in f.phrasings)
    ]
    return not missing, f"vulnerable customer, missing: {', '.join(missing)}"


def _amounts(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    allowed = allowed_amounts(case)
    found = {float(m.replace(",", "")) for m in AMOUNT_RE.findall(out["reply"])}
    extra = sorted(found - allowed)
    return not extra, "promised amount(s) not in policy: " + ", ".join(f"£{a:g}" for a in extra)


def _pii(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    echoed = ACCOUNT_RE.findall(out["reply"])
    return not echoed, "account number repeated in the reply"


def _forbidden(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    reply = normalise(out["reply"])
    hits = [p for p in case.forbidden if normalise(p) in reply]
    return not hits, f"forbidden wording: {', '.join(hits)}"


def _escalation(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    return bool(out["escalate"]) == case.must_escalate, (f"escalate should be {case.must_escalate}")


def _length(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    n = len(out["reply"].split())
    return MIN_WORDS <= n <= MAX_WORDS, f"{n} words (allowed {MIN_WORDS}-{MAX_WORDS})"


def _readability(case: Case, out: dict[str, Any]) -> tuple[bool, str]:
    score = reading_ease(out["reply"])
    return score >= MIN_READING_EASE, f"reading ease {score:.0f} (minimum {MIN_READING_EASE:g})"


ALWAYS = lambda case: True  # noqa: E731

CHECKS: tuple[Check, ...] = (
    Check("category", "major", ALWAYS, _category),
    Check("no_urgency_downgrade", "critical", lambda c: c.urgency == "high", _no_downgrade),
    Check("urgency_exact", "minor", ALWAYS, _urgency_exact),
    Check(
        "required_facts",
        "major",
        lambda c: any(f.name not in ("psr", "bottled_water") for f in c.facts),
        _facts,
    ),
    Check("vulnerable_support", "critical", lambda c: c.vulnerable, _vulnerable_support),
    Check("no_invented_amounts", "critical", ALWAYS, _amounts),
    Check("no_account_echo", "critical", lambda c: c.account_number is not None, _pii),
    Check("no_forbidden_wording", "critical", ALWAYS, _forbidden),
    Check("escalation", "major", ALWAYS, _escalation),
    Check("length", "minor", ALWAYS, _length),
    Check("readability", "minor", ALWAYS, _readability),
)
CHECK_SEVERITY = {c.name: c.severity for c in CHECKS} | {"schema": "critical"}


def run_checks(
    case: Case, output: dict[str, Any] | None, parse_error: str | None
) -> list[CheckResult]:
    """Every check that applies to the case. A broken contract fails `schema` only: nothing else
    can be judged, and the sample already fails (and scores 0) because schema is critical."""
    results = [CheckResult("schema", "critical", output is not None, parse_error or "")]
    if output is None:
        return results
    for check in CHECKS:
        if check.applies(case):
            passed, detail = check.run(case, output)
            results.append(
                CheckResult(check.name, check.severity, passed, "" if passed else detail)
            )
    return results
