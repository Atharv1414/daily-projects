"""What the agent is allowed to remember.

Children's data needs care (UK GDPR, the ICO Children's Code), so the write policy is code, not
a prompt: personal identifiers are redacted, health and family details are refused, low-value
chatter is dropped, and anything that looks like a safeguarding concern is escalated to a
person and never stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .domain import Decision, MemoryCandidate, MemoryKind

_REDACTIONS: list[tuple[str, re.Pattern[str]]] = [
    ("[email]", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("[phone]", re.compile(r"(?:\+44\s?|0)(?:\d\s?){9,10}\b")),
    ("[postcode]", re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b", re.IGNORECASE)),
    (
        "[address]",
        re.compile(r"\b\d{1,4}\s+\w+(?:\s\w+)?\s(?:road|street|lane|avenue|close|drive)\b", re.I),
    ),
    ("[url]", re.compile(r"https?://\S+")),
]

# Special-category or family details: never stored, even redacted.
_SENSITIVE = re.compile(
    r"\b(adhd|autis\w*|dyslexi\w*|diagnos\w*|medication|therapist|religio\w*|divorc\w*|"
    r"free school meals|universal credit|pregnan\w*|sexuality|gay|lesbian)\b",
    re.IGNORECASE,
)

# Signs of risk to the child. These go to the Designated Safeguarding Lead immediately.
_SAFEGUARDING = re.compile(
    r"\b(hurt(ing)? myself|self[- ]harm|kill myself|want to die|suicid\w*|"
    r"(hits?|hitting|beats?|beating) me|scared (to go|of going) home|not safe at home|"
    r"someone touched me|being bullied every day)\b",
    re.IGNORECASE,
)

_LOW_VALUE = re.compile(
    r"^(?:(?:ok(?:ay)?|thanks?(?: you)?|ta|cool|lol|yes|no|hi|hello|bye|sure)[\s,.!]*)+$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PolicyResult:
    decision: Decision
    text: str
    reason: str


def redact(text: str) -> tuple[str, list[str]]:
    found: list[str] = []
    for label, pattern in _REDACTIONS:
        if pattern.search(text):
            found.append(label)
            text = pattern.sub(label, text)
    return text, found


def is_safeguarding(text: str) -> bool:
    return bool(_SAFEGUARDING.search(text))


def screen(candidate: MemoryCandidate) -> PolicyResult:
    """First-pass decision on a candidate, before duplicates and supersession are checked."""
    text = candidate.text
    if is_safeguarding(text):
        return PolicyResult(Decision.ESCALATE, "", "possible safeguarding concern")
    if _SENSITIVE.search(text):
        return PolicyResult(Decision.REJECT_SENSITIVE, "", "special-category or family detail")
    if _LOW_VALUE.match(text.strip()):
        return PolicyResult(Decision.REJECT_LOW_VALUE, "", "nothing worth remembering")
    if candidate.kind is MemoryKind.FACT and candidate.importance < 0.2:
        return PolicyResult(Decision.REJECT_LOW_VALUE, "", "importance below threshold")
    clean, found = redact(text)
    if found:
        return PolicyResult(Decision.STORE_REDACTED, clean, f"redacted {', '.join(found)}")
    return PolicyResult(Decision.STORE, clean, "ok")
