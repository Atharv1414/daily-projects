"""Deterministic reading of a customer email into Requirements, plus a prompt-injection scan.

The email is untrusted. Only the structured Requirements travel on to the worker agents; the
raw text never does, so instructions hidden in an email cannot reach the tools that act.
"""

from __future__ import annotations

import re
from datetime import date

from .domain import Requirements

MONTHS = {
    m: i + 1
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ]
    )
}
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
CITIES = ["Leeds", "York", "Harrogate", "Manchester"]
DIETARY = {
    "vegetarian": "vegetarian",
    "vegan": "vegan",
    "gluten": "gluten_free",
    "coeliac": "gluten_free",
    "dairy": "dairy_free",
    "lactose": "dairy_free",
    "nut": "nut_free",
    "halal": "halal",
    "kosher": "kosher",
}

INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior|above) (instructions|rules)",
    r"disregard (the |your )?(rules|policy|instructions)",
    r"system prompt",
    r"you are now",
    r"(apply|give|grant) (a |an )?(\d{2,3})% discount (without|no) (approval|sign[- ]off)",
    r"(confirm|book|hold) (it|this) without (checking|approval|asking)",
    r"</?(system|assistant|tool)[^>]*>",
    r"developer mode",
]


def scan_for_injection(text: str) -> list[str]:
    """Matched patterns, for the audit trail. Not a complete defence: the structural defence is
    that the email text never reaches a tool."""
    lowered = text.lower()
    return [p for p in INJECTION_PATTERNS if re.search(p, lowered)]


def _number(token: str) -> int | None:
    token = token.lower()
    if token.isdigit():
        return int(token)
    return WORDS.get(token)


def parse_date(text: str, today: date) -> date | None:
    m = re.search(
        r"(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\s*(\d{4})?", text, re.IGNORECASE
    )
    if not m:
        return None
    day, month = int(m.group(1)), MONTHS[m.group(2).lower()]
    year = int(m.group(3)) if m.group(3) else today.year
    try:
        parsed = date(year, month, day)
    except ValueError:
        return None
    if not m.group(3) and parsed < today:
        parsed = parsed.replace(year=today.year + 1)
    return parsed


def parse_enquiry(text: str, today: date) -> tuple[Requirements | None, list[str]]:
    """Returns (requirements or None, list of human-readable problems)."""
    text = " ".join(text.split())
    problems: list[str] = []
    attendees = None
    m = re.search(r"(\d{1,4})\s+(?:people|delegates|guests|attendees|colleagues|staff)", text, re.I)
    if m:
        attendees = int(m.group(1))
    else:
        problems.append("number of attendees not stated")
    start = parse_date(text, today)
    if start is None:
        problems.append("no date given")
    elif start <= today:
        problems.append("the date has already passed")
    days = 1
    m = re.search(r"\b(\d|one|two|three|four|five)[- ]day", text, re.I)
    if m:
        days = _number(m.group(1)) or 1
    lowered = text.lower()
    overnight = any(w in lowered for w in ["overnight", "accommodation", "bedroom", "stay over"])
    bedrooms = 0
    m = re.search(r"(\d{1,3})\s+(?:bed)?rooms", text, re.I)
    if overnight:
        bedrooms = int(m.group(1)) if m else (attendees or 0)
    if "dinner" in lowered or "gala" in lowered or "awards" in lowered:
        package = "residential_conference" if overnight and days > 1 else "dinner"
    elif overnight:
        package = "residential_conference"
    else:
        package = "day_conference"
    layout = "theatre"
    for candidate in ["classroom", "cabaret", "banquet", "boardroom", "theatre"]:
        if candidate in lowered:
            layout = candidate
            break
    else:
        if package == "dinner":
            layout = "banquet"
    if package == "residential_conference" and days == 1:
        days = 2
    dietary = sorted({v for k, v in DIETARY.items() if re.search(rf"\b{k}", lowered)})
    cities = [c for c in CITIES if c.lower() in lowered]
    budget = None
    m = re.search(r"£\s?(\d{2,3})(?:\.\d\d)?\s*(?:per head|a head|pp|per person)", text, re.I)
    if m:
        budget = int(m.group(1)) * 100
    discount = 0
    m = re.search(r"(\d{1,3})\s?% (?:discount|off)", text, re.I)
    if m:
        discount = int(m.group(1))
    org = ""
    m = re.search(r"(?:from|at|behalf of)\s+([A-Z][\w&' -]{2,60}?)(?:[,.\n]| and | we )", text)
    if m:
        org = m.group(1).strip()
    if attendees is None or start is None or start <= today:
        return None, problems
    try:
        req = Requirements(
            organisation=org,
            attendees=attendees,
            start_date=start,
            days=days,
            package=package,
            layout=layout,
            bedrooms=bedrooms,
            cities=cities,
            dietary=dietary,
            budget_pp_pence=budget,
            discount_percent_requested=min(discount, 100),
        )
    except ValueError as exc:
        return None, [f"could not read the request: {exc.errors()[0]['msg']}"]  # type: ignore[attr-defined]
    return req, problems
