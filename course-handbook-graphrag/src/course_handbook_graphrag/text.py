"""Tokenising and the patterns that recognise handbook entities in free text."""

from __future__ import annotations

import re

STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "has",
        "how",
        "i",
        "in",
        "is",
        "it",
        "its",
        "me",
        "module",
        "modules",
        "my",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "will",
        "with",
        "would",
        "you",
        "your",
        "before",
        "after",
        "there",
        "their",
        "be",
    ]
)

TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
MODULE_CODE = re.compile(r"\b([A-Z]{3}\d{4})\b")
STAFF_NAME = re.compile(r"\b(Dr|Prof) ([A-Z][a-z]+)(?: ([A-Z][a-z]+))?\b")


def stem(token: str) -> str:
    """A deliberately light stemmer: plural and -ing/-ed endings only, so codes and names survive
    intact.
    """
    for suffix in ("ing", "ed", "es", "s"):
        if (
            len(token) > len(suffix) + 3
            and token.endswith(suffix)
            and not token[-len(suffix) - 1].isdigit()
        ):
            return token[: -len(suffix)]
    return token


def tokens(text: str) -> list[str]:
    return [stem(t) for t in TOKEN.findall(text.lower()) if t not in STOPWORDS]


def module_codes(text: str) -> list[str]:
    return MODULE_CODE.findall(text)


def staff_mentions(text: str) -> list[tuple[str, str, str | None]]:
    """(title, first-or-surname, surname-or-None) for each "Dr X Y" / "Prof Y" mention."""
    return [(t, a, b or None) for t, a, b in STAFF_NAME.findall(text)]


def normalise(answer: str) -> str:
    return re.sub(r"\s+", " ", answer.strip().rstrip(".").lower())
