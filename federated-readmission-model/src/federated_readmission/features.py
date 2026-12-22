"""Turns discharges into model inputs using fixed clinical ranges.

Scaling by each trust's own mean would mean sharing those means, which costs privacy, and would
hide real differences between trusts. Ranges any clinician would recognise need no data at all.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import DIAGNOSES

# column: (typical value, spread, log scale). The typical value also fills gaps.
RANGES: dict[str, tuple[float, float, bool]] = {
    "age": (68, 17, False),
    "imd_decile": (5.5, 2.9, False),
    "stay_days": (3, 0.8, True),
    "admissions_12m": (0, 0.7, True),
    "ae_visits_6m": (1, 0.7, True),
    "comorbidities": (1, 1.6, False),
    "medicines": (5, 3, False),
    "frailty": (4, 1.7, False),
    "haemoglobin": (130, 16, False),
    "sodium": (138, 4, False),
    "creatinine": (85, 0.4, True),
    "albumin": (37, 5, False),
}
FLAGS = ("male", "lives_alone", "care_home", "weekend_discharge")
MAY_BE_MISSING = ("frailty", "haemoglobin", "sodium", "creatinine", "albumin")
LIMIT = 4.0
"""Inputs are cut off at four spreads from typical, so no record can be extreme."""

FEATURE_NAMES: tuple[str, ...] = (
    *RANGES,
    "short_stay",
    *FLAGS,
    *(f"{name}_missing" for name in MAY_BE_MISSING),
    *(f"diagnosis_{name}" for name in DIAGNOSES),
)


def to_matrix(frame: pd.DataFrame) -> np.ndarray:
    missing = set(RANGES) | set(FLAGS) | {"diagnosis"}
    missing -= set(frame.columns)
    if missing:
        raise ValueError(f"missing columns: {', '.join(sorted(missing))}")
    unknown = set(frame["diagnosis"]) - set(DIAGNOSES)
    if unknown:
        raise ValueError(f"unknown diagnosis groups: {', '.join(sorted(map(str, unknown)))}")

    columns = []
    for name, (typical, spread, log) in RANGES.items():
        values = frame[name].to_numpy(dtype=float)
        if log:
            values, typical = np.log1p(np.maximum(values, 0)), np.log1p(typical)
        scaled = np.clip((values - typical) / spread, -LIMIT, LIMIT)
        columns.append(np.nan_to_num(scaled, nan=0.0))
    columns.append((frame["stay_days"].to_numpy(dtype=float) <= 1).astype(float))
    columns.extend(np.nan_to_num(frame[name].to_numpy(dtype=float)) for name in FLAGS)
    columns.extend(frame[name].isna().to_numpy(dtype=float) for name in MAY_BE_MISSING)
    diagnosis = frame["diagnosis"].to_numpy()
    columns.extend((diagnosis == name).astype(float) for name in DIAGNOSES)
    return np.column_stack(columns)


def to_labels(frame: pd.DataFrame) -> np.ndarray:
    labels = frame["readmitted"].to_numpy(dtype=float)
    if not np.isin(labels, (0.0, 1.0)).all():
        raise ValueError("readmitted must be 0 or 1")
    return labels


def lace_style_score(frame: pd.DataFrame) -> np.ndarray:
    """A bedside points score after LACE (van Walraven et al., 2010): length of stay, acuity,
    comorbidities, emergency visits. Everyone here was an emergency, so acuity adds the same 3."""
    stay = np.select(
        [frame["stay_days"] <= day for day in (1, 2, 3, 6, 13)], [1, 2, 3, 4, 5], default=7
    )
    comorbidity = np.where(frame["comorbidities"] >= 4, 5, frame["comorbidities"])
    visits = np.minimum(frame["ae_visits_6m"], 4)
    return np.asarray(stay + 3 + comorbidity + visits, dtype=float)
