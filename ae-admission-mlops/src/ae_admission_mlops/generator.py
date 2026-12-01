"""Synthetic emergency department attendances for Wyvern Valley NHS Trust (fictional).

Each month is generated from its own seeded random stream, so any month can be regenerated on
its own and the data is identical on every machine. The data contains the operational changes
a real ED sees, which the MLOps layer must notice and survive:

* **Winter pressure** (Dec-Feb): more respiratory and frail elderly attendances.
* **2026-04 Urgent Treatment Centre opens** next door: 45% of minor walk-in cases go there
  instead, so the case mix (and admission rate) of the ED shifts. *Covariate shift.*
* **2026-07 electronic record upgrade**: NEWS2 is not recorded for 40% of ambulance arrivals
  for one month. *Data-quality incident.*
* **2026-10 same-day emergency care (SDEC)**: many chest-pain patients at triage 2-3 are now
  treated and discharged the same day, so the relation between features and admission
  changes. *Concept drift.*

It is also messy: ~0.3% duplicate records, ~0.05% impossible ages and ~1% missing deprivation
deciles.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FIRST_MONTH = pd.Period("2025-01", freq="M")
LAST_MONTH = pd.Period("2026-12", freq="M")

UTC_OPENS = pd.Period("2026-04", freq="M")
EPR_INCIDENT = pd.Period("2026-07", freq="M")
SDEC_OPENS = pd.Period("2026-10", freq="M")

ARRIVAL_MODES = ("ambulance", "walk_in", "gp_referral", "other")
COMPLAINTS = (
    "respiratory",
    "chest_pain",
    "abdominal",
    "injury_minor",
    "injury_major",
    "frailty_falls",
    "neuro",
    "mental_health",
    "other",
)
COMPLAINT_EFFECT = {
    "respiratory": 0.55,
    "chest_pain": 0.45,
    "abdominal": 0.35,
    "injury_minor": -1.6,
    "injury_major": 0.75,
    "frailty_falls": 0.6,
    "neuro": 0.5,
    "mental_health": -0.1,
    "other": -0.3,
}
TRIAGE_EFFECT = {1: 2.4, 2: 1.4, 3: 0.45, 4: -0.7, 5: -1.5}
MODE_EFFECT = {"ambulance": 0.95, "walk_in": -0.35, "gp_referral": 0.7, "other": 0.0}


def all_months() -> list[pd.Period]:
    return list(pd.period_range(FIRST_MONTH, LAST_MONTH, freq="M"))


def _is_winter(month: pd.Period) -> bool:
    return month.month in (12, 1, 2)


def generate_month(month: pd.Period, n: int = 5200, seed: int = 2026) -> pd.DataFrame:
    """Generate one month of attendances (before cleaning)."""
    month_index = (month - FIRST_MONTH).n
    rng = np.random.default_rng([seed, month_index])
    winter = _is_winter(month)
    n_month = int(n * (1.12 if winter else 1.0))

    # Complaint mix shifts in winter towards respiratory and frailty.
    weights = np.array([0.11, 0.09, 0.12, 0.24, 0.07, 0.08, 0.07, 0.08, 0.14])
    if winter:
        weights = weights * np.array([1.8, 1.0, 1.0, 0.85, 1.0, 1.3, 1.0, 1.0, 1.0])
    weights = weights / weights.sum()
    complaint = rng.choice(COMPLAINTS, size=n_month, p=weights)

    elderly_bias = np.isin(complaint, ["frailty_falls", "respiratory"])
    age = np.where(
        elderly_bias,
        rng.normal(74, 14, n_month),
        rng.gamma(4.0, 10.5, n_month),
    )
    age = np.clip(np.round(age), 0, 104).astype(int)

    p_ambulance = np.clip(0.12 + 0.005 * np.maximum(age - 40, 0) + 0.12 * elderly_bias, 0, 0.85)
    u = rng.random(n_month)
    arrival_mode = np.where(
        u < p_ambulance,
        "ambulance",
        np.where(u < p_ambulance + 0.12, "gp_referral", np.where(u < 0.96, "walk_in", "other")),
    )

    severity = rng.normal(0, 1, n_month) + 0.02 * (age - 45) + 0.6 * (arrival_mode == "ambulance")
    severity += np.where(complaint == "injury_minor", -1.3, 0.0)
    triage = np.digitize(severity, [-1.6, -0.5, 0.7, 2.0])  # 0..4
    triage_category = 5 - triage  # 1 (immediate) .. 5 (non-urgent)

    news2 = np.clip(np.round(rng.poisson(np.clip(1.0 + 1.1 * severity, 0.2, None))), 0, 15)
    news2 = news2.astype(float)
    imd_decile = rng.integers(1, 11, n_month).astype(float)
    prior = rng.poisson(0.5 + 0.015 * np.maximum(age - 50, 0) + 0.08 * (11 - imd_decile) / 10)
    care_home = (age >= 75) & (rng.random(n_month) < 0.14)
    sex = rng.choice(["F", "M"], size=n_month)
    day = rng.integers(0, month.days_in_month, n_month)
    hour = np.clip(np.round(rng.normal(14, 5, n_month)), 0, 23).astype(int)
    arrival_at = (
        month.to_timestamp()
        + pd.to_timedelta(day, unit="D")
        + pd.to_timedelta(hour, unit="h")
        + pd.to_timedelta(rng.integers(0, 60, n_month), unit="m")
    )

    logit = (
        -1.95
        + 0.03 * (age - 50)
        + np.vectorize(MODE_EFFECT.get)(arrival_mode)
        + np.vectorize(TRIAGE_EFFECT.get)(triage_category)
        + 0.2 * news2
        + np.vectorize(COMPLAINT_EFFECT.get)(complaint)
        + 0.6 * care_home
        + 0.07 * np.minimum(prior, 8)
        + 0.5 * ((age >= 75) & (complaint == "frailty_falls"))
        + 0.2 * ((hour >= 22) | (hour <= 5))
        - 0.03 * (imd_decile - 5.5)
        + (0.25 if winter else 0.0) * (complaint == "respiratory")
    )
    if month >= SDEC_OPENS:
        sdec = (complaint == "chest_pain") & np.isin(triage_category, [2, 3])
        logit = logit - 2.0 * sdec
    admitted = rng.random(n_month) < 1.0 / (1.0 + np.exp(-logit))

    frame = pd.DataFrame(
        {
            "attendance_id": [f"ED{month.strftime('%Y%m')}{i:06d}" for i in range(n_month)],
            "arrival_at": arrival_at,
            "age": age.astype(float),
            "sex": sex,
            "arrival_mode": arrival_mode,
            "triage_category": triage_category.astype(int),
            "news2": news2,
            "complaint_group": complaint,
            "imd_decile": imd_decile,
            "prior_attendances_12m": prior.astype(int),
            "care_home": care_home,
            "admitted": admitted,
        }
    )

    if month >= UTC_OPENS:
        minor = (frame["arrival_mode"] == "walk_in") & frame["triage_category"].isin([4, 5])
        diverted = minor & (rng.random(len(frame)) < 0.45)
        frame = frame.loc[~diverted]

    if month == EPR_INCIDENT:
        lost = (frame["arrival_mode"] == "ambulance") & (rng.random(len(frame)) < 0.40)
        frame.loc[lost, "news2"] = np.nan

    # Ordinary messiness.
    frame.loc[rng.random(len(frame)) < 0.02, "news2"] = np.nan
    frame.loc[rng.random(len(frame)) < 0.01, "imd_decile"] = np.nan
    bad_age = rng.random(len(frame)) < 0.0005
    frame.loc[bad_age, "age"] = 150.0
    duplicates = frame.sample(frac=0.003, random_state=int(rng.integers(0, 2**31)))
    frame = pd.concat([frame, duplicates], ignore_index=True)
    frame["month"] = str(month)
    return frame.sort_values("arrival_at", kind="stable").reset_index(drop=True)


def generate_range(
    start: pd.Period, end: pd.Period, n: int = 5200, seed: int = 2026
) -> pd.DataFrame:
    months = pd.period_range(start, end, freq="M")
    return pd.concat([generate_month(m, n=n, seed=seed) for m in months], ignore_index=True)
