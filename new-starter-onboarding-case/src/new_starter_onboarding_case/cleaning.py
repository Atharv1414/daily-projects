"""Cleaning the HR export, with a log of every rule and how many rows it touched."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .config import DATA_END
from .datagen import ALIASES


@dataclass
class CleaningLog:
    steps: list[tuple[str, int]] = field(default_factory=list)

    def add(self, rule: str, rows: int) -> None:
        self.steps.append((rule, int(rows)))

    def as_markdown(self) -> str:
        lines = ["| Rule | Rows affected |", "|---|---:|"]
        lines += [f"| {rule} | {rows:,} |" for rule, rows in self.steps]
        return "\n".join(lines)


def clean_log(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningLog]:
    log = CleaningLog()
    df = raw.copy()
    log.add("Rows in the export", len(df))

    rename = {v: k for k, vs in ALIASES.items() for v in vs}
    renamed = df["activity"].isin(rename)
    df.loc[renamed, "activity"] = df.loc[renamed, "activity"].map(rename)
    log.add("Activity names standardised (e.g. 'RTW check passed')", renamed.sum())

    missing = df["timestamp"].isna()
    log.add("Dropped: no timestamp", missing.sum())
    df = df[~missing]

    end = pd.Timestamp(DATA_END) + pd.Timedelta(days=1)
    bad = (df["timestamp"] < pd.Timestamp("2024-01-01")) | (df["timestamp"] > end)
    log.add("Dropped: impossible timestamp (1970 clock reset, or after the extract)", bad.sum())
    df = df[~bad]

    dupes = df.duplicated(["case_id", "activity", "timestamp"])
    log.add("Dropped: exact duplicate rows", dupes.sum())
    df = df[~dupes]

    # Events before the case's offer are mis-keyed; the offer anchors every case.
    offer = df[df["activity"] == "Offer accepted"].groupby("case_id")["timestamp"].min()
    no_offer = ~df["case_id"].isin(offer.index)
    log.add("Dropped: cases whose offer row was lost", df.loc[no_offer, "case_id"].nunique())
    df = df[~no_offer]
    before = df["timestamp"] < df["case_id"].map(offer)
    log.add("Dropped: event dated before the offer", before.sum())
    df = df[~before]

    df = df.sort_values(["case_id", "timestamp", "activity"]).reset_index(drop=True)
    log.add("Rows kept", len(df))
    log.add("Cases kept", df["case_id"].nunique())
    return df, log


def clean_hires(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    for col in ("offer_date", "planned_start", "start_date"):
        df[col] = pd.to_datetime(df[col])
    return df
