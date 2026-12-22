"""Row-level validation: split a contract-conformant file into clean rows and rejects."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

import pandas as pd

from .contract import ALLOWED_PAYMENTS, ALLOWED_TICKET_TYPES, CONTRACT_COLUMNS


@dataclass
class ValidationResult:
    clean: pd.DataFrame  # contract columns, typed, plus row_number
    rejects: pd.DataFrame  # columns: row_number, ticket_id, reason, raw_record


def validate_rows(raw: pd.DataFrame, file_date: date, depot: str) -> ValidationResult:
    """Apply business rules to a raw all-string frame and return typed clean rows.

    Every rejected row keeps its original values and the first rule it broke, so
    the source system can be asked to fix and resend it. Rules:

    * ``ticket_id`` present and unique within the file
    * ``sold_at`` parses and falls on the file's business date
    * ``depot`` matches the depot that sent the file
    * ``fare_pence`` is a non-negative integer
    * ``ticket_type`` and ``payment_method`` are in the allowed sets
    """
    df = raw[CONTRACT_COLUMNS].copy()
    df.insert(0, "row_number", range(2, len(df) + 2))  # line number in the CSV, header is 1
    sold_at = pd.to_datetime(df["sold_at"], errors="coerce", format="ISO8601")
    fare = pd.to_numeric(df["fare_pence"], errors="coerce")

    checks: list[tuple[str, pd.Series]] = [
        ("missing ticket_id", df["ticket_id"].fillna("").str.strip() == ""),
        ("unparseable sold_at", sold_at.isna()),
        ("sold_at outside file date", sold_at.notna() & (sold_at.dt.date != file_date)),
        ("depot does not match file", df["depot"] != depot),
        ("fare_pence not an integer", fare.isna() | (fare % 1 != 0)),
        ("negative fare", fare < 0),
        ("unknown ticket_type", ~df["ticket_type"].isin(ALLOWED_TICKET_TYPES)),
        ("unknown payment_method", ~df["payment_method"].isin(ALLOWED_PAYMENTS)),
        ("missing stop", df["board_stop"].fillna("").eq("") | df["alight_stop"].fillna("").eq("")),
    ]
    reason = pd.Series(pd.NA, index=df.index, dtype="object")
    for label, mask in checks:
        reason = reason.where(reason.notna() | ~mask.fillna(True), label)

    dup = df["ticket_id"].duplicated(keep="first") & reason.isna()
    reason = reason.where(~dup, "duplicate ticket_id in file")

    bad = reason.notna()
    rejects = pd.DataFrame(
        {
            "row_number": df.loc[bad, "row_number"],
            "ticket_id": df.loc[bad, "ticket_id"].replace("", None),
            "reason": reason[bad],
            "raw_record": [json.dumps(r) for r in raw.loc[bad].to_dict("records")],
        }
    ).reset_index(drop=True)

    clean = df.loc[~bad].copy()
    clean["sold_at"] = sold_at[~bad]
    clean["fare_pence"] = fare[~bad].astype("int64")
    return ValidationResult(clean=clean.reset_index(drop=True), rejects=rejects)
