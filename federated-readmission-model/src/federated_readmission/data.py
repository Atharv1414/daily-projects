"""Synthetic emergency discharges from trusts that differ as real ones do.

One row is a patient's first emergency discharge in the period, so protecting a row protects a
patient. Trusts differ in size, in who they serve, in how fully they record comorbidities, in which
blood tests they take, and in how many patients come back for reasons no column explains.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import DataConfig

DIAGNOSES = (
    "heart_failure",
    "copd",
    "pneumonia",
    "uti",
    "stroke",
    "hip_fracture",
    "gastro",
    "other",
)
_DIAGNOSIS_EFFECT = np.array([0.55, 0.45, 0.10, 0.05, -0.15, -0.10, 0.05, -0.20])
_NAMES = (
    "Aldermoor",
    "Breckfield",
    "Calder Vale",
    "Dunmere",
    "Eastwater",
    "Fennimore",
    "Garrowby",
    "Hartsedge",
    "Inglewhite",
    "Kestle Bay",
    "Larkhill",
    "Moorgate",
    "Netherby",
    "Orme Valley",
)
_SIZES = (14000, 10500, 8000, 6500, 5000, 3800, 2800, 2000, 1500, 1100, 800, 600, 3000, 1200)


@dataclass(frozen=True)
class Trust:
    name: str
    train: pd.DataFrame
    validation: pd.DataFrame
    test: pd.DataFrame


@dataclass(frozen=True)
class Network:
    members: tuple[Trust, ...]
    joiners: tuple[Trust, ...]


@dataclass(frozen=True)
class _Profile:
    """What makes one trust different."""

    age_shift: float
    deprivation: float
    coding_depth: float
    lab_missing: float
    frailty_missing: float
    baseline: float
    mix: np.ndarray


def _profile(rng: np.random.Generator) -> _Profile:
    return _Profile(
        age_shift=rng.normal(0, 5),
        deprivation=rng.uniform(-0.8, 0.8),
        coding_depth=rng.uniform(0.45, 1.0),
        lab_missing=rng.uniform(0.02, 0.25),
        frailty_missing=rng.uniform(0.1, 0.7),
        baseline=rng.normal(-2.62, 0.28),
        mix=rng.dirichlet(np.array([10, 10, 14, 10, 7, 7, 14, 28]) * 0.7),
    )


def _discharges(n: int, profile: _Profile, rng: np.random.Generator) -> pd.DataFrame:
    age = np.clip(rng.normal(68 + profile.age_shift, 17, n), 18, 102).round()
    old = (age - 68) / 17
    imd = np.clip(np.round(5.5 - 2.2 * profile.deprivation + rng.normal(0, 2.6, n)), 1, 10)
    sickness = rng.normal(0, 1, n) + 0.35 * old - 0.06 * (imd - 5.5)

    diagnosis = rng.choice(len(DIAGNOSES), size=n, p=profile.mix)
    comorbidity = rng.poisson(np.exp(0.35 + 0.42 * sickness + 0.22 * old))
    admissions = rng.poisson(np.exp(-0.75 + 0.62 * sickness))
    ae_visits = admissions + rng.poisson(np.exp(-0.5 + 0.35 * sickness - 0.05 * (imd - 5.5)))
    stay = np.ceil(np.exp(rng.normal(1.25 + 0.28 * sickness + 0.12 * old, 0.75, n)))
    medicines = rng.poisson(np.exp(1.55 + 0.22 * sickness + 0.18 * old))
    frailty = np.clip(np.round(3.4 + 1.1 * old + 0.9 * sickness + rng.normal(0, 0.8, n)), 1, 9)
    haemoglobin = np.clip(rng.normal(131 - 6.5 * sickness, 14, n), 55, 190).round()
    sodium = np.clip(rng.normal(138.3 - 0.9 * sickness, 3.6, n), 112, 160).round()
    creatinine = np.clip(np.exp(rng.normal(4.42 + 0.16 * sickness + 0.08 * old, 0.33, n)), 25, 900)
    albumin = np.clip(rng.normal(37 - 2.1 * sickness, 4.6, n), 12, 55).round()
    alone = rng.uniform(size=n) < np.clip(0.24 + 0.09 * old, 0.05, 0.6)
    care_home = rng.uniform(size=n) < np.clip(0.05 + 0.05 * old + 0.03 * (frailty - 4), 0.0, 0.6)
    weekend = rng.uniform(size=n) < 0.22

    logit = (
        profile.baseline
        + _DIAGNOSIS_EFFECT[diagnosis]
        + 0.42 * np.log1p(admissions) * 1.6
        + 0.20 * np.log1p(ae_visits)
        + 0.16 * np.minimum(comorbidity, 6)
        + 0.10 * np.maximum(frailty - 4, 0)
        # Very short stays are often too short, and long ones mean trouble.
        + 0.22 * np.abs(np.log(stay) - 1.1)
        + 0.022 * np.maximum(134 - sodium, 0)
        + 0.010 * np.maximum(110 - haemoglobin, 0)
        + 0.035 * np.maximum(33 - albumin, 0)
        + 0.0016 * np.maximum(creatinine - 120, 0)
        + 0.035 * np.maximum(medicines - 8, 0)
        # Going home alone matters most for the frail. A care home provides cover.
        + 0.38 * alone * (frailty >= 5)
        - 0.35 * care_home
        + 0.14 * weekend * alone
        - 0.035 * (imd - 5.5)
        + rng.normal(0, 0.35, n)
    )
    readmitted = rng.uniform(size=n) < 1 / (1 + np.exp(-logit))

    frame = pd.DataFrame(
        {
            "age": age,
            "male": (rng.uniform(size=n) < 0.48).astype(float),
            "imd_decile": imd,
            "diagnosis": np.array(DIAGNOSES)[diagnosis],
            "stay_days": stay,
            "admissions_12m": admissions.astype(float),
            "ae_visits_6m": ae_visits.astype(float),
            # A shallow coder records only some of what the patient has.
            "comorbidities": rng.binomial(comorbidity, profile.coding_depth).astype(float),
            "medicines": medicines.astype(float),
            "frailty": frailty,
            "haemoglobin": haemoglobin,
            "sodium": sodium,
            "creatinine": creatinine.round(),
            "albumin": albumin,
            "lives_alone": alone.astype(float),
            "care_home": care_home.astype(float),
            "weekend_discharge": weekend.astype(float),
            "readmitted": readmitted.astype(int),
        }
    )
    # Bloods are skipped more often for people who look well, so a gap is itself a signal.
    looks_well = 1 / (1 + np.exp(1.2 * sickness))
    for column in ("haemoglobin", "sodium", "creatinine", "albumin"):
        skipped = rng.uniform(size=n) < np.clip(2 * profile.lab_missing * looks_well, 0, 0.95)
        frame.loc[skipped, column] = np.nan
    unscored = (rng.uniform(size=n) < profile.frailty_missing) | (age < 65)
    frame.loc[unscored, "frailty"] = np.nan
    return frame


def make_network(config: DataConfig) -> Network:
    """Builds the trusts, members first. Each has its own seed, so adding one changes no other."""
    total = config.trusts + config.joiners
    if not config.trusts >= 2 or total > len(_NAMES):
        raise ValueError(f"need at least 2 members and at most {len(_NAMES)} trusts in all")
    seeds = np.random.SeedSequence(config.seed).spawn(total)
    trusts = []
    for index, seed in enumerate(seeds):
        rng = np.random.default_rng(seed)
        size = max(60, round(_SIZES[index] * config.scale))
        trusts.append(_split(_NAMES[index], _discharges(size, _profile(rng), rng)))
    return Network(tuple(trusts[: config.trusts]), tuple(trusts[config.trusts :]))


def _split(name: str, frame: pd.DataFrame) -> Trust:
    """First 65% to train on, next 10% to validate, latest 25% to test."""
    first, second = int(len(frame) * 0.65), int(len(frame) * 0.75)
    parts = (frame.iloc[:first], frame.iloc[first:second], frame.iloc[second:])
    return Trust(name, *(part.reset_index(drop=True) for part in parts))
