"""UK VAT registration number check digits (HMRC's modulus 97 and 97-55 schemes)."""

from __future__ import annotations

import re

_WEIGHTS = (8, 7, 6, 5, 4, 3, 2)


def normalise(raw: str) -> str:
    """'gb 123 4567 89' -> 'GB123456789'."""
    return re.sub(r"\s+", "", raw).upper()


def is_valid_uk_vat(raw: str) -> bool:
    """True if the number has a GB prefix, nine digits and valid check digits.

    The weighted sum of the first seven digits plus the two-digit check must be a multiple of
    97 (older numbers) or be a multiple of 97 after adding 55 (numbers issued from 2010).
    """
    number = normalise(raw)
    match = re.fullmatch(r"GB(\d{9})", number)
    if not match:
        return False
    digits = match.group(1)
    total = sum(int(d) * w for d, w in zip(digits[:7], _WEIGHTS, strict=True)) + int(digits[7:])
    return total % 97 == 0 or (total + 55) % 97 == 0


def make_uk_vat(seven_digits: str) -> str:
    """Builds a valid (old-scheme) VAT number from seven digits. Used by the data generator."""
    if not re.fullmatch(r"\d{7}", seven_digits):
        raise ValueError("need seven digits")
    weighted = sum(int(d) * w for d, w in zip(seven_digits, _WEIGHTS, strict=True))
    check = (-weighted) % 97
    return f"GB{seven_digits}{check:02d}"
