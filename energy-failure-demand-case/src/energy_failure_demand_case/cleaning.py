"""Cleaning rules, each one logged with how many rows it touched."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from . import config as c

_SPELLINGS = {
    "bill high": "bill_high",
    "est bill": "bill_estimated",
    "bill est": "bill_estimated",
    "cot": "moving",
    "change of tenancy": "moving",
    "smets fault": "smart_fault",
    "smart fault": "smart_fault",
}
LONGEST_REAL_CALL = 180.0


@dataclass
class CleaningLog:
    rows: list[tuple[str, int, str]] = field(default_factory=list)

    def add(self, rule: str, touched: int, action: str) -> None:
        self.rows.append((rule, int(touched), action))

    def touched(self, rule: str) -> int:
        return next(n for r, n, _ in self.rows if r == rule)


def tidy_code(code: str) -> str:
    plain = " ".join(code.strip().lower().replace("-", " ").replace("_", " ").split())
    known = plain.replace(" ", "_")
    return known if known in c.REASON or known in c.VAGUE else _SPELLINGS.get(plain, "general")


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningLog]:
    log = CleaningLog()
    df = raw.drop(columns=["problem"], errors="ignore").copy()

    before = len(df)
    df = df.drop_duplicates("contact_id")
    log.add("Exported twice", before - len(df), "kept one")

    tidy = df["reason_code"].map({code: tidy_code(code) for code in df["reason_code"].unique()})
    log.add("Reason code spelled differently", (tidy != df["reason_code"]).sum(), "standardised")
    df["reason_code"] = tidy

    channel = df["channel"].str.strip().str.lower()
    log.add("Channel spelled differently", (channel != df["channel"]).sum(), "standardised")
    df["channel"] = channel

    negative = df["handle_minutes"] < 0
    log.add("Handling time below zero", negative.sum(), "sign removed")
    df.loc[negative, "handle_minutes"] = df.loc[negative, "handle_minutes"].abs()

    # Runs after the sign fix, so a stuck timer with a minus sign is caught too.
    stuck = df["handle_minutes"] > LONGEST_REAL_CALL
    typical = df.loc[~stuck].groupby("reason_code")["handle_minutes"].median()
    log.add("Handling time over three hours", stuck.sum(), "set to the median for the reason")
    df.loc[stuck, "handle_minutes"] = df.loc[stuck, "reason_code"].map(typical)

    log.add("No customer number", df["customer_id"].isna().sum(), "kept, but can't be linked")
    df["date"] = df["started_at"].dt.normalize()
    return df.sort_values(["started_at", "contact_id"]).reset_index(drop=True), log
