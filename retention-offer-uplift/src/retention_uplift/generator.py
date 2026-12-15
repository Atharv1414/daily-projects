"""Synthetic pilot for Fibrelark Broadband, an invented UK provider.

Customers near the end of their contract are split at random: half are phoned with a discount, half
are left alone. Because the data is made up, the true effect of the offer on every customer is
known. It is returned separately and never reaches a model.

Four kinds of customer drive the result, overlapping and never labelled:

* price-sensitive customers with a rival network in the street: the offer keeps many of them;
* movers and people fed up with faults: likely to leave, and a discount hardly matters;
* settled customers: staying anyway, so a discount is money given away;
* dormant customers on an old price: the call itself reminds them to look around.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

REGIONS = ("North West", "Yorkshire", "Midlands", "South West", "London", "Scotland", "Wales")
PAYMENTS = ("direct_debit", "card", "cash_or_cheque")


@dataclass(frozen=True)
class Pilot:
    raw: pd.DataFrame  # what the CRM exports, faults included
    truth: pd.DataFrame  # customer_id, stay probability without and with the offer


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def _customers(n: int, rng: np.random.Generator) -> pd.DataFrame:
    tenure = np.clip(rng.gamma(2.0, 22.0, n), 6, 240).round()
    speed = rng.choice([36, 67, 150, 500, 900], n, p=[0.18, 0.37, 0.25, 0.14, 0.06])
    base_price = np.interp(speed, [36, 67, 150, 500, 900], [27.0, 30.0, 34.0, 41.0, 52.0])
    price = np.round(base_price + 0.045 * tenure + rng.normal(0, 2.5, n), 2)
    price_rise = np.where(rng.random(n) < 0.62, rng.gamma(2.2, 2.6, n), 0.0).round(1)
    rival = rng.random(n) < np.where(speed >= 150, 0.45, 0.62)
    faults = rng.negative_binomial(0.7, 0.45, n)
    usage = np.round(np.exp(rng.normal(5.6, 0.75, n)) * (speed / 100) ** 0.25)
    age = np.clip(rng.normal(37 + 0.11 * tenure, 14, n), 18, 94).round()
    return pd.DataFrame(
        {
            "customer_id": [f"FB{i:07d}" for i in range(1, n + 1)],
            "region": rng.choice(REGIONS, n, p=[0.17, 0.15, 0.2, 0.12, 0.16, 0.12, 0.08]),
            "tenure_months": tenure,
            "age": age,
            "speed_mbps": speed,
            "monthly_price": price,
            "price_rise_pct": price_rise,
            "rival_fibre": rival.astype(int),
            "usage_gb": usage,
            "faults_90d": faults,
            "calls_90d": rng.poisson(0.35 + 0.6 * faults + 0.04 * price_rise),
            "days_to_contract_end": rng.integers(1, 61, n),
            "auto_renewals": np.minimum((tenure // 24).astype(int), rng.poisson(1.1, n) + 1),
            "address_change_enquiry": (rng.random(n) < 0.045).astype(int),
            "payment_method": rng.choice(PAYMENTS, n, p=[0.82, 0.13, 0.05]),
            "visited_prices_page": (rng.random(n) < 0.08 + 0.012 * price_rise).astype(int),
        }
    )


def stay_probabilities(c: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """True chance that each customer is still here after 90 days, without and with the offer."""
    tenure = c["tenure_months"].to_numpy(float)
    rise = c["price_rise_pct"].to_numpy(float)
    rival = c["rival_fibre"].to_numpy(float)
    faults = c["faults_90d"].to_numpy(float)
    moving = c["address_change_enquiry"].to_numpy(float)
    looking = c["visited_prices_page"].to_numpy(float)

    shopping = _sigmoid(-1.9 + 0.34 * rise + 1.1 * looking) * rival
    leave = _sigmoid(
        -3.1
        + 2.8 * shopping
        + 0.42 * np.minimum(faults, 5)
        + 3.2 * moving
        - 0.006 * np.minimum(tenure, 120)
        + 0.35 * (c["payment_method"].to_numpy() != "direct_debit")
    )
    # A discount answers "too expensive". It does not mend a line or stop a house move.
    persuaded = 0.72 * shopping * (1 - 0.8 * moving) * np.exp(-0.45 * faults)
    # Long-settled customers who have not been in touch: the call prompts them to compare.
    dormant = (
        (tenure > 60) & (c["calls_90d"].to_numpy() == 0) & (c["auto_renewals"].to_numpy() >= 2)
    )
    leave_offer = leave * (1 - persuaded) + 0.055 * dormant * (1 - leave)
    return 1 - leave, 1 - leave_offer


def _add_mess(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """What a CRM export really looks like."""
    n = len(df)
    out = df.copy()
    out["usage_gb"] = out["usage_gb"].astype(float)
    out.loc[rng.random(n) < 0.03, "usage_gb"] = np.nan
    out.loc[rng.random(n) < 0.05, "age"] = np.nan
    out.loc[rng.random(n) < 0.002, "age"] = 1900.0  # a birth year typed into the age box
    messy_region = rng.random(n) < 0.04
    out.loc[messy_region, "region"] = " " + out.loc[messy_region, "region"].str.lower()
    pence = rng.random(n) < 0.004
    out.loc[pence, "monthly_price"] = (out.loc[pence, "monthly_price"] * 100).round()
    repeats = out.sample(frac=0.012, random_state=int(rng.integers(1 << 31)))
    return pd.concat([out, repeats]).sample(
        frac=1.0, random_state=int(rng.integers(1 << 31)), ignore_index=True
    )


def generate_pilot(customers: int, seed: int) -> Pilot:
    rng = np.random.default_rng(seed)
    df = _customers(customers, rng)
    stay_without, stay_with = stay_probabilities(df)
    offered = rng.permutation(np.arange(customers) % 2)
    stayed = rng.random(customers) < np.where(offered == 1, stay_with, stay_without)
    df["offered"] = offered
    df["stayed_90d"] = stayed.astype(int)
    # Known only after the call. Tempting, very predictive, and useless for deciding who to call.
    reached = (rng.random(customers) < 0.8) & (offered == 1)
    df["call_outcome"] = np.select(
        [offered == 0, ~reached, stayed], ["not_called", "no_answer", "accepted"], "declined"
    )
    truth = pd.DataFrame(
        {
            "customer_id": df["customer_id"],
            "stay_without": stay_without,
            "stay_with": stay_with,
        }
    )
    return Pilot(raw=_add_mess(df, rng), truth=truth)


def generate_agent_log(customers: int, seed: int) -> Pilot:
    """The data the company already had: agents chose who got an offer.

    They offered discounts to people who rang up to complain or looked likely to go, which is why
    a simple comparison of this data is misleading.
    """
    rng = np.random.default_rng(seed)
    df = _customers(customers, rng)
    stay_without, stay_with = stay_probabilities(df)
    chance = np.clip(
        0.08 + 0.1 * np.minimum(df["calls_90d"], 4) + 0.35 * (1 - stay_without), 0.02, 0.9
    )
    offered = (rng.random(customers) < chance).astype(int)
    df["offered"] = offered
    df["stayed_90d"] = (
        rng.random(customers) < np.where(offered == 1, stay_with, stay_without)
    ).astype(int)
    truth = pd.DataFrame(
        {
            "customer_id": df["customer_id"],
            "stay_without": stay_without,
            "stay_with": stay_with,
        }
    )
    return Pilot(raw=df, truth=truth)
