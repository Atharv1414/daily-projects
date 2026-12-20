"""One spelling for each identifier, and finding identifiers inside free text."""

from __future__ import annotations

import re
from collections.abc import Iterator
from enum import StrEnum


class Kind(StrEnum):
    EMAIL = "email"
    CARD = "card"
    PHONE = "phone"


STRONG = (Kind.EMAIL, Kind.CARD)
"""Identifiers that belong to one person. A phone does not: households share them, and treating a
shared number as proof of identity would erase the wrong person."""

_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_CARD = re.compile(r"(?<![\d+])9826(?:[ -]?\d{4}){3}(?!\d)")
_PHONE = re.compile(r"(?<![\d+])(?:\+44\s?\(?0?\)?\s?|0044\s?|0)7(?:[ -]?\d){9}(?!\d)")


def normalise_email(text: str) -> str | None:
    """Lower case, no surrounding space. Dots and +tags stay: they can be different mailboxes."""
    cleaned = text.strip().lower()
    return cleaned if _EMAIL.fullmatch(cleaned) else None


def normalise_card(text: str) -> str | None:
    digits = re.sub(r"[ -]", "", text.strip())
    return digits if re.fullmatch(r"9826\d{12}", digits) else None


def normalise_phone(text: str) -> str | None:
    """UK mobiles as +447…, whichever way they were typed."""
    digits = re.sub(r"[^\d]", "", text)
    digits = re.sub(r"^(?:0044|44)0?", "", digits).removeprefix("0")
    return f"+44{digits}" if re.fullmatch(r"7\d{9}", digits) else None


NORMALISERS = {
    Kind.EMAIL: normalise_email,
    Kind.CARD: normalise_card,
    Kind.PHONE: normalise_phone,
}


def find(text: str) -> Iterator[tuple[Kind, str, tuple[int, int]]]:
    """Every identifier in a text: its kind, its normal form and where it is."""
    for kind, pattern in ((Kind.EMAIL, _EMAIL), (Kind.CARD, _CARD), (Kind.PHONE, _PHONE)):
        for match in pattern.finditer(text):
            # A full stop after an address is punctuation, not part of it.
            value = NORMALISERS[kind](match.group().strip("'."))
            if value:
                yield kind, value, match.span()


def redact(text: str, names: tuple[str, ...] = ()) -> str:
    """Replaces identifiers and the given names with labels, for the copy that analysts read."""
    spans = sorted(((span, kind) for kind, _, span in find(text)), reverse=True)
    for (start, end), kind in spans:
        text = f"{text[:start]}[{kind}]{text[end:]}"
    for name in sorted({p for n in names for p in (n, *n.split())}, key=len, reverse=True):
        if len(name) > 1:
            text = re.sub(rf"\b{re.escape(name)}\b", "[name]", text, flags=re.IGNORECASE)
    return text


def introduced(body: str) -> tuple[str, ...]:
    """The name a ticket opens with: "Hello, Amelia Davies here."

    Names have no pattern of their own, so this only catches the form the help desk uses.
    """
    start, _, rest = body.partition(", ")
    name, marker, _ = rest.partition(" here.")
    return (name,) if start == "Hello" and marker else ()
