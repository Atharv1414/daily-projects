"""Cleaning rules for the CRM export, each one counted in a log."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from . import config as c

CENTRE_NAMES = {ce.name for ce in c.CENTRES}
_CENTRE_ALIASES = {"marrowfield lc": "Marrowfield", "stanbury x": "Stanbury Cross"}
_TIER_ALIASES = {
    "off peak": "off_peak",
    "off-peak": "off_peak",
    "offpeak": "off_peak",
    "standard": "standard",
    "premium": "premium",
    "premium+classes": "premium",
    "concession": "concession",
    "conc.": "concession",
}
_REASONS = {"left": "left", "changed tier": "switched", "": "active"}


@dataclass
class CleaningLog:
    rows_in: int = 0
    steps: list[tuple[str, int]] = field(default_factory=list)

    def add(self, rule: str, rows: int) -> None:
        self.steps.append((rule, rows))

    @property
    def rows_out(self) -> int:
        return self.rows_in - sum(n for rule, n in self.steps if rule.startswith("dropped"))


def normalise_centre(name: str) -> str | None:
    key = re.sub(r"\s+", " ", str(name)).strip().lower()
    if key in _CENTRE_ALIASES:
        return _CENTRE_ALIASES[key]
    for real in CENTRE_NAMES:
        if real.lower() == key:
            return real
    return None


def normalise_tier(name: str) -> str | None:
    return _TIER_ALIASES.get(str(name).strip().lower())


def clean_spells(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningLog]:
    """Return one valid row per spell with typed dates, plus a log of every rule applied."""
    log = CleaningLog(rows_in=len(raw))
    df = raw.copy()

    test = df["member_id"].astype(str).str.upper().str.startswith("TEST")
    log.add("dropped staff test accounts", int(test.sum()))
    df = df[~test]

    dup = df.duplicated()
    log.add("dropped exact duplicate rows", int(dup.sum()))
    df = df[~dup]

    centre = df["centre"].map(normalise_centre)
    log.add("fixed centre spelling", int((centre.notna() & (centre != df["centre"])).sum()))
    log.add("dropped unknown centre", int(centre.isna().sum()))
    df = df.assign(centre=centre)[centre.notna()]

    tier = df["tier"].map(normalise_tier)
    known = {"Off Peak", "Standard", "Premium", "Concession"}
    log.add("fixed tier spelling", int((tier.notna() & ~df["tier"].isin(known)).sum()))
    log.add("dropped missing tier", int(tier.isna().sum()))
    df = df.assign(tier=tier)[tier.notna()]

    start = pd.to_datetime(df["start_date"], format="%d/%m/%Y", errors="coerce")
    end = pd.to_datetime(df["end_date"].replace("", None), format="%d/%m/%Y", errors="coerce")
    has_end = df["end_date"].fillna("").astype(str).str.strip().ne("")
    unreadable = start.isna() | (has_end & end.isna())
    log.add("dropped unreadable date", int(unreadable.sum()))
    bad = ~unreadable & end.notna() & (end < start)
    log.add("dropped end date before start date", int(bad.sum()))
    df = df.assign(start=start, end=end)[~(unreadable | bad)]

    reason = df["end_reason"].fillna("").str.strip().str.lower().map(_REASONS)
    df = df.assign(status=reason.fillna("left"))
    df.loc[df["end"].isna(), "status"] = "active"

    df = df.assign(member_id=df["member_id"].astype(int))
    df = df[["spell_id", "member_id", "centre", "tier", "start", "end", "status"]]
    return df.sort_values(["member_id", "start"]).reset_index(drop=True), log
