"""Finding the date of loss in a question, so the right edition of the wording can be used."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MONTHS = {
    m: i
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
        ],
        1,
    )
}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9

_M = r"(?P<month>" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
PATTERNS = (
    ("iso", re.compile(r"\b(?P<year>20\d\d)-(?P<mon>\d\d)-(?P<day>\d\d)\b")),
    ("uk_numeric", re.compile(r"\b(?P<day>\d{1,2})/(?P<mon>\d{1,2})/(?P<year>20\d\d)\b")),
    (
        "day_month_year",
        re.compile(
            r"\b(?P<day>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _M + r"\s+(?P<year>20\d\d)\b", re.I
        ),
    ),
    (
        "month_day_year",
        re.compile(_M + r"\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<year>20\d\d)\b", re.I),
    ),
    ("month_year", re.compile(r"\b" + _M + r"\s+(?P<year>20\d\d)\b", re.I)),
)


@dataclass(frozen=True)
class FoundDate:
    day: date
    text: str
    precision: str  # "day" or "month"


def find_loss_date(question: str) -> FoundDate | None:
    """The first date in the question. UK order for numeric dates (03/04/2025 is 3 April). A
    bare month is read as
    its 15th: editions here change on the 1st, so a month never straddles two editions."""
    for name, pattern in PATTERNS:
        m = pattern.search(question)
        if not m:
            continue
        g = m.groupdict()
        month = int(g["mon"]) if g.get("mon") else MONTHS[g["month"].lower().rstrip(".")]
        day = int(g["day"]) if g.get("day") else 15
        try:
            found = date(int(g["year"]), month, day)
        except ValueError:
            continue
        return FoundDate(found, m.group(0), "month" if name == "month_year" else "day")
    return None
