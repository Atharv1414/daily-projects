"""Data contract for ED attendance extracts.

Checks schema, allowed values, ranges, duplicates and null rates. Row-level problems (duplicates,
impossible values) are quarantined and counted; table-level problems (a column missing, a null
rate above the error threshold) raise DataContractError so that no model is trained on them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

from .exceptions import DataContractError
from .generator import ARRIVAL_MODES, COMPLAINTS

Severity = Literal["info", "warning", "error"]

REQUIRED_COLUMNS: dict[str, str] = {
    "attendance_id": "string",
    "arrival_at": "datetime",
    "age": "number",
    "sex": "string",
    "arrival_mode": "string",
    "triage_category": "number",
    "news2": "number",
    "complaint_group": "string",
    "imd_decile": "number",
    "prior_attendances_12m": "number",
    "care_home": "bool",
    "admitted": "bool",
    "month": "string",
}

RANGES: dict[str, tuple[float, float]] = {
    "age": (0, 110),
    "triage_category": (1, 5),
    "news2": (0, 20),
    "imd_decile": (1, 10),
    "prior_attendances_12m": (0, 100),
}

ALLOWED: dict[str, tuple[str, ...]] = {
    "sex": ("F", "M"),
    "arrival_mode": ARRIVAL_MODES,
    "complaint_group": COMPLAINTS,
}

NULLABLE = {"news2": (0.05, 0.25), "imd_decile": (0.05, 0.25)}  # (warn, error) null rates


@dataclass(frozen=True)
class Issue:
    severity: Severity
    check: str
    column: str
    detail: str
    rows: int = 0


@dataclass
class ValidationReport:
    rows_in: int
    rows_out: int
    issues: list[Issue] = field(default_factory=list)
    null_rates: dict[str, float] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)

    @property
    def quarantined(self) -> int:
        return self.rows_in - self.rows_out

    def summary(self) -> str:
        worst = max((i.severity for i in self.issues), key=_rank, default="info")
        return f"{self.rows_in} in, {self.rows_out} out, {len(self.issues)} issues (worst: {worst})"


def _rank(severity: str) -> int:
    return {"info": 0, "warning": 1, "error": 2}[severity]


def _check_type(series: pd.Series, kind: str) -> bool:
    if kind == "number":
        return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    if kind == "bool":
        return pd.api.types.is_bool_dtype(series)
    if kind == "datetime":
        return pd.api.types.is_datetime64_any_dtype(series)
    return pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series)


def validate(frame: pd.DataFrame) -> tuple[pd.DataFrame, ValidationReport]:
    """Validate and clean an extract. Returns the clean frame and a report.

    Raises DataContractError if a required column is missing or has the wrong type, because
    nothing downstream can be trusted in that case.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        raise DataContractError(f"missing required columns: {missing}")
    wrong = [c for c, kind in REQUIRED_COLUMNS.items() if not _check_type(frame[c], kind)]
    if wrong:
        raise DataContractError(f"columns with the wrong type: {wrong}")

    report = ValidationReport(rows_in=len(frame), rows_out=len(frame))
    clean = frame

    duplicated = clean["attendance_id"].duplicated(keep="first")
    if duplicated.any():
        report.issues.append(
            Issue(
                "info",
                "duplicates",
                "attendance_id",
                "duplicate records dropped",
                int(duplicated.sum()),
            )
        )
        clean = clean.loc[~duplicated]

    bad_rows = pd.Series(False, index=clean.index)
    for column, (low, high) in RANGES.items():
        values = clean[column]
        out_of_range = values.notna() & ((values < low) | (values > high))
        if out_of_range.any():
            report.issues.append(
                Issue(
                    "warning",
                    "range",
                    column,
                    f"outside [{low}, {high}] quarantined",
                    int(out_of_range.sum()),
                )
            )
            bad_rows |= out_of_range
    for column, allowed in ALLOWED.items():
        invalid = ~clean[column].isin(allowed)
        if invalid.any():
            report.issues.append(
                Issue(
                    "warning",
                    "allowed_values",
                    column,
                    "unknown category quarantined",
                    int(invalid.sum()),
                )
            )
            bad_rows |= invalid
    for column in REQUIRED_COLUMNS:
        if column in NULLABLE:
            continue
        nulls = clean[column].isna()
        if nulls.any():
            report.issues.append(
                Issue(
                    "warning",
                    "not_null",
                    column,
                    "null in a required field quarantined",
                    int(nulls.sum()),
                )
            )
            bad_rows |= nulls
    clean = clean.loc[~bad_rows]

    for column, (warn, error) in NULLABLE.items():
        rate = float(clean[column].isna().mean()) if len(clean) else 0.0
        report.null_rates[column] = round(rate, 4)
        if rate > error:
            report.issues.append(
                Issue("error", "null_rate", column, f"null rate {rate:.1%} above {error:.0%}")
            )
        elif rate > warn:
            report.issues.append(
                Issue("warning", "null_rate", column, f"null rate {rate:.1%} above {warn:.0%}")
            )

    report.rows_out = len(clean)
    return clean.reset_index(drop=True), report
