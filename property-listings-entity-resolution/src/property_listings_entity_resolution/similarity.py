"""String and field comparators, and the comparison vector the matcher learns from.

Jaro-Winkler is written out rather than imported so its behaviour is visible and tested. Every
field is reduced to a few agreement levels (0 = disagree, higher = stronger agreement, -1 = one
side missing). Discrete levels are what the Fellegi-Sunter model estimates probabilities for.
"""

from __future__ import annotations

import re

from .models import Comparison, Listing

MISSING = -1


def jaro(a: str, b: str) -> float:
    if a == b:
        return 1.0 if a else 0.0
    if not a or not b:
        return 0.0
    window = max(len(a), len(b)) // 2 - 1
    a_flags = [False] * len(a)
    b_flags = [False] * len(b)
    matches = 0
    for i, ch in enumerate(a):
        lo, hi = max(0, i - window), min(len(b), i + window + 1)
        for j in range(lo, hi):
            if not b_flags[j] and b[j] == ch:
                a_flags[i] = b_flags[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    transpositions = 0
    j = 0
    for i, flagged in enumerate(a_flags):
        if flagged:
            while not b_flags[j]:
                j += 1
            if a[i] != b[j]:
                transpositions += 1
            j += 1
    m = float(matches)
    return (m / len(a) + m / len(b) + (m - transpositions / 2) / m) / 3


def jaro_winkler(a: str, b: str, prefix_scale: float = 0.1) -> float:
    score = jaro(a, b)
    prefix = 0
    for x, y in zip(a[:4], b[:4], strict=False):
        if x != y:
            break
        prefix += 1
    return score + prefix * prefix_scale * (1 - score)


def token_jaccard(a: str, b: str) -> float:
    left, right = set(a.split()), set(b.split())
    if not left and not right:
        return 1.0
    return len(left & right) / len(left | right)


UNIT = re.compile(r"^([0-9]+)([A-Z]?)$")


def unit_key(listing: Listing) -> tuple[str | None, str | None]:
    """(building number, unit) so "FLAT 1, 14" and "14A" can be recognised as the same home.

    Letters map to flat numbers (A=1, B=2), which is the most common convention; when it is wrong
    the levels below still record only partial agreement rather than a full match.
    """
    number, unit = listing.house_number, listing.flat
    if number and (found := UNIT.match(number)):
        number, letter = found.group(1), found.group(2)
        if letter and not unit:
            unit = str(ord(letter) - 64)
    if unit and unit.isalpha() and len(unit) == 1:
        unit = str(ord(unit) - 64)
    return number, unit


FIELDS = ("number", "unit", "name", "street", "town", "postcode", "bedrooms", "price", "type")


def compare(a: Listing, b: Listing) -> Comparison:
    """Builds the agreement vector for a pair, one level per field in FIELDS."""
    a_num, a_unit = unit_key(a)
    b_num, b_unit = unit_key(b)
    levels = (
        _exact(a_num, b_num),
        # Two houses that both lack a flat number tell us nothing: MISSING, not agreement.
        MISSING if a_unit is None or b_unit is None else int(a_unit == b_unit),
        _exact(a.house_name, b.house_name),
        _string_level(a.street, b.street),
        _string_level(a.town, b.town),
        _postcode_level(a.postcode, b.postcode),
        _bedrooms_level(a.bedrooms, b.bedrooms),
        _price_level(a.price_pence, b.price_pence),
        MISSING
        if "unknown" in (a.property_type, b.property_type)
        else int(a.property_type == b.property_type),
    )
    return Comparison(a.listing_id, b.listing_id, levels)


def _exact(a: str | None, b: str | None) -> int:
    if a is None or b is None:
        return MISSING
    return 1 if a == b else 0


def _string_level(a: str, b: str) -> int:
    if not a or not b:
        return MISSING
    if a == b:
        return 3
    score = max(jaro_winkler(a, b), token_jaccard(a, b))
    return 2 if score >= 0.92 else 1 if score >= 0.8 else 0


def _postcode_level(a: str | None, b: str | None) -> int:
    if a is None or b is None:
        return MISSING
    if a == b:
        return 2
    return 1 if a[:-2] == b[:-2] else 0  # same sector


def _bedrooms_level(a: int | None, b: int | None) -> int:
    if a is None or b is None:
        return MISSING
    return 2 if a == b else 1 if abs(a - b) == 1 else 0


def _price_level(a: int, b: int) -> int:
    # Prices change (cuts, "offers over") so close is good evidence, identical is better.
    ratio = min(a, b) / max(a, b)
    return 3 if ratio == 1 else 2 if ratio >= 0.94 else 1 if ratio >= 0.85 else 0


LEVEL_COUNTS = (2, 2, 2, 4, 4, 3, 3, 4, 2)
