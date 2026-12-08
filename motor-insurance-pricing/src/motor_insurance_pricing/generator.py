"""Synthetic UK private motor book: five policy years, renewals, claims and dirty data.

The true claim process is known (it lives in this file only), so tests can check that the
models recover it. Features a pricing team would really have: driver age, licence years,
no-claims discount (NCD), ABI vehicle group, vehicle age and value, annual mileage, region,
cover, voluntary excess, payment method and a telematics box. Policyholders renew year to year,
growing older and earning or losing NCD, which is what makes a naive random split leak.

Deliberate problems for the cleaning step: duplicated policy rows from a system migration,
missing mileage, vehicle values keyed in pence, impossible exposures, claims dated outside the
policy year, duplicated claims and nil (withdrawn) claims.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import Settings

REGIONS: dict[str, float] = {  # true frequency relativity (log scale applied below)
    "London": 1.35,
    "South East": 1.00,
    "North West": 1.15,
    "West Midlands": 1.12,
    "Yorkshire and the Humber": 1.05,
    "North East": 1.00,
    "East Midlands": 1.00,
    "East of England": 0.95,
    "South West": 0.85,
    "Wales": 0.92,
    "Scotland": 0.88,
    "Northern Ireland": 1.10,
}
REGION_WEIGHTS = np.array([14, 14, 11, 9, 8, 4, 7, 9, 9, 5, 8, 2], dtype=float)

CLAIM_TYPES = (
    "accidental damage",
    "third-party property",
    "third-party injury",
    "theft",
    "windscreen",
)


@dataclass(frozen=True)
class Book:
    policies: pd.DataFrame
    claims: pd.DataFrame


def true_log_frequency(df: pd.DataFrame) -> np.ndarray:
    """Annual claim frequency (log scale) of the data-generating process."""
    age = df["driver_age"].to_numpy(dtype=float)
    vg = df["vehicle_group"].to_numpy(dtype=float)
    mileage = df["annual_mileage"].to_numpy(dtype=float)
    region = df["region"].map(REGIONS).to_numpy(dtype=float)
    return (
        np.log(0.072)
        + 1.3 * np.exp(-(age - 17) / 5.5)
        + 0.35 * np.maximum(0.0, age - 70) / 10
        + 0.018 * (vg - 20)
        + 0.45 * np.log(mileage / 8000)
        - 0.075 * df["ncd_years"].to_numpy(dtype=float)
        + np.log(region)
        + 0.35 * ((age < 25) & (vg >= 30))  # young drivers in powerful cars: an interaction
        - 0.18 * df["telematics"].to_numpy(dtype=float)
        + 0.12 * (df["payment"] == "monthly").to_numpy(dtype=float)
        - 0.12 * (df["cover"] == "tpft").to_numpy(dtype=float)
        - 0.0004 * df["voluntary_excess"].to_numpy(dtype=float)
        + 0.03 * (df["vehicle_age"].to_numpy(dtype=float) > 10)
    )


def _new_customers(rng: np.random.Generator, n: int, start_id: int) -> pd.DataFrame:
    age = np.clip(np.round(17 + rng.gamma(2.3, 13.0, n)), 17, 89).astype(int)
    licence = np.clip(age - 17 - rng.integers(0, 6, n), 0, None)
    young = age < 25
    vg = np.clip(np.round(rng.normal(np.where(young, 14, 22), 9)), 1, 50).astype(int)
    vehicle_age = np.clip(np.round(rng.gamma(2.0, 3.2, n)), 0, 25).astype(int)
    value = np.round(np.exp(rng.normal(9.6 + 0.025 * vg - 0.09 * vehicle_age, 0.35)), -1)
    return pd.DataFrame(
        {
            "policyholder_id": np.arange(start_id, start_id + n),
            "driver_age": age,
            "licence_years": licence,
            "ncd_years": np.minimum(licence, rng.integers(0, 10, n)),
            "vehicle_group": vg,
            "vehicle_age": vehicle_age,
            "vehicle_value": value,
            "annual_mileage": np.round(np.exp(rng.normal(np.log(7500), 0.45, n)), -2),
            "region": rng.choice(list(REGIONS), n, p=REGION_WEIGHTS / REGION_WEIGHTS.sum()),
            "cover": np.where(rng.random(n) < 0.86, "comprehensive", "tpft"),
            "voluntary_excess": rng.choice([0, 100, 250, 500], n, p=[0.35, 0.3, 0.25, 0.1]),
            "payment": np.where(rng.random(n) < np.where(young, 0.75, 0.45), "monthly", "annual"),
            "telematics": rng.random(n) < np.where(young, 0.35, 0.04),
        }
    )


def _current_tariff(df: pd.DataFrame) -> np.ndarray:
    """The insurer's existing rating: one-way factors from an old study. It knows age bands,
    NCD, region and vehicle group, but not mileage, telematics or the young-driver interaction,
    and its regional view is out of date. This is the baseline any new model must beat."""
    age = df["driver_age"].to_numpy()
    age_factor = np.select([age < 21, age < 25, age < 30, age < 70], [3.1, 2.0, 1.35, 1.0], 1.15)
    ncd_factor = np.exp(-0.06 * df["ncd_years"].to_numpy())
    vg_factor = np.exp(0.015 * (df["vehicle_group"].to_numpy() - 20))
    old_regions = {k: 1.0 + 0.5 * (v - 1.0) for k, v in REGIONS.items()}  # under-reacts
    region_factor = df["region"].map(old_regions).to_numpy()
    base_pure_premium = 0.072 * 3_300
    loaded = base_pure_premium * age_factor * ncd_factor * vg_factor * region_factor
    return np.round((loaded + 62) / (1 - 0.12 - 0.05) * 1.12, 2)


def _claims_for_year(
    rng: np.random.Generator, pol: pd.DataFrame, year: int, start_claim_id: int
) -> pd.DataFrame:
    lam = np.exp(true_log_frequency(pol)) * pol["exposure"].to_numpy()
    counts = rng.poisson(lam)
    idx = np.repeat(np.arange(len(pol)), counts)
    if idx.size == 0:
        return pd.DataFrame()
    rows = pol.iloc[idx].reset_index(drop=True)
    n = len(rows)
    young = rows["driver_age"].to_numpy() < 25
    comp = (rows["cover"] == "comprehensive").to_numpy()
    p_injury = np.where(young, 0.14, 0.08)
    u = rng.random(n)
    claim_type = np.select(
        [u < p_injury, u < p_injury + 0.25, u < p_injury + 0.30, u < p_injury + 0.40],
        ["third-party injury", "third-party property", "theft", "windscreen"],
        "accidental damage",
    )
    # TPFT does not cover own damage or windscreen: those become third-party property.
    claim_type = np.where(
        ~comp & np.isin(claim_type, ["accidental damage", "windscreen"]),
        "third-party property",
        claim_type,
    )
    value = rows["vehicle_value"].to_numpy()
    london = (rows["region"] == "London").to_numpy()
    severity = np.select(
        [
            claim_type == "third-party injury",
            claim_type == "third-party property",
            claim_type == "theft",
            claim_type == "windscreen",
        ],
        [
            # whiplash-reform era injury: lognormal body with a Pareto tail of serious cases
            np.where(
                rng.random(n) < 0.04,
                60_000 * (1 - rng.random(n)) ** (-1 / 1.6),
                rng.lognormal(np.log(9_000), 0.8, n),
            ),
            rng.lognormal(np.log(2_600) + 0.15 * london, 0.6, n),
            value * rng.uniform(0.6, 1.0, n),
            rng.lognormal(np.log(420), 0.25, n),
        ],
        rng.lognormal(np.log(2_400) + 0.25 * np.log(value / 15_000), 0.7, n),
    )
    severity = np.where(rng.random(n) < 0.03, 0.0, severity)  # withdrawn: nil claims
    start = pd.Timestamp(f"{year}-01-01")
    days = (rng.random(n) * rows["exposure"].to_numpy() * 365).astype(int)
    return pd.DataFrame(
        {
            "claim_id": np.arange(start_claim_id, start_claim_id + n),
            "policy_id": rows["policy_id"].to_numpy(),
            "claim_date": start + pd.to_timedelta(days, unit="D"),
            "claim_type": claim_type,
            "incurred": np.round(severity, 2),
        }
    )


def generate_book(settings: Settings) -> Book:
    """Five policy years with ~80% retention. Deterministic for a seed."""
    rng = np.random.default_rng(settings.seed)
    n = settings.policies_per_year
    customers = _new_customers(rng, n, start_id=1)
    next_id = n + 1
    policy_frames: list[pd.DataFrame] = []
    claim_frames: list[pd.DataFrame] = []
    next_claim = 1
    for year in range(settings.first_year, settings.last_year + 1):
        pol = customers.copy()
        pol["policy_year"] = year
        pol["policy_id"] = [f"P{year}-{i:06d}" for i in range(len(pol))]
        cancelled = rng.random(len(pol)) < 0.10
        pol["exposure"] = np.where(cancelled, np.round(rng.uniform(0.05, 1.0, len(pol)), 3), 1.0)
        pol["current_premium"] = _current_tariff(pol)
        claims = _claims_for_year(rng, pol, year, next_claim)
        next_claim += len(claims)
        policy_frames.append(pol)
        claim_frames.append(claims)

        # Renewal: claimants lapse more; survivors age, earn or lose NCD, sometimes change car.
        claimed = pol["policy_id"].isin(claims["policy_id"]) if len(claims) else False
        stay = rng.random(len(pol)) < np.where(claimed, 0.65, 0.82)
        stay &= ~cancelled
        kept = pol.loc[stay, customers.columns].copy()
        kept_claimed = np.asarray(claimed)[stay] if len(claims) else np.zeros(len(kept), bool)
        kept["driver_age"] += 1
        kept["licence_years"] += 1
        kept["ncd_years"] = np.where(
            kept_claimed, np.maximum(0, kept["ncd_years"] - 2), np.minimum(9, kept["ncd_years"] + 1)
        )
        kept["vehicle_age"] += 1
        change = rng.random(len(kept)) < 0.15
        fresh = _new_customers(rng, int(change.sum()), 0)
        for col in ("vehicle_group", "vehicle_age", "vehicle_value"):
            kept.loc[change, col] = fresh[col].to_numpy()
        newcomers = _new_customers(rng, n - len(kept), next_id)
        next_id += len(newcomers)
        customers = pd.concat([kept, newcomers], ignore_index=True)

    policies = pd.concat(policy_frames, ignore_index=True)
    claims = pd.concat(claim_frames, ignore_index=True)
    return _add_data_problems(rng, policies, claims)


def _add_data_problems(
    rng: np.random.Generator, policies: pd.DataFrame, claims: pd.DataFrame
) -> Book:
    policies = policies.copy()
    claims = claims.copy()
    n = len(policies)
    policies.loc[rng.random(n) < 0.05, "annual_mileage"] = np.nan
    pence = rng.random(n) < 0.002
    policies.loc[pence, "vehicle_value"] = policies.loc[pence, "vehicle_value"] * 100
    bad_exposure = rng.random(n) < 0.001
    policies.loc[bad_exposure, "exposure"] = rng.choice([-1.0, 0.0, 1.5], int(bad_exposure.sum()))
    dupes = policies.sample(frac=0.005, random_state=int(rng.integers(1 << 31)))
    policies = pd.concat([policies, dupes], ignore_index=True)

    m = len(claims)
    outside = rng.random(m) < 0.005
    claims.loc[outside, "claim_date"] = claims.loc[outside, "claim_date"] + pd.Timedelta(days=400)
    claim_dupes = claims.sample(frac=0.003, random_state=int(rng.integers(1 << 31)))
    claims = pd.concat([claims, claim_dupes], ignore_index=True)
    order = rng.permutation(len(policies))
    return Book(policies.iloc[order].reset_index(drop=True), claims)
