"""Seeded generator for a realistic B2B SaaS subscription book.

Produces two tables:

* ``accounts`` - one row per customer account (plan, billing, channel, region,
  onboarding flag, signup month and churn month if churned).
* ``snapshots`` - one row per account per active month with seats and MRR.

The behaviour is built in on purpose so the analysis has something real to find:
churn depends on plan, billing term, onboarding and acquisition channel, early
tenure is riskier, and a Starter price rise in April 2025 lifts churn for a quarter.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

START = pd.Period("2024-01", freq="M")
END = pd.Period("2025-12", freq="M")
PRICE_RISE_MONTH = pd.Period("2025-04", freq="M")

PLANS = {
    # share, seat range, price per seat (GBP), base monthly churn hazard, annual billing share
    "Starter": (0.55, (1, 6), 12.0, 0.050, 0.20),
    "Growth": (0.33, (5, 31), 20.0, 0.028, 0.40),
    "Enterprise": (0.12, (30, 201), 32.0, 0.012, 0.70),
}
STARTER_PRICE_AFTER_RISE = 14.0
CHANNELS = {
    "Organic": (0.35, 1.0),
    "Paid Search": (0.30, 1.35),
    "Partner": (0.15, 0.8),
    "Outbound": (0.20, 0.9),
}
REGIONS = {"UK": 0.45, "EU": 0.30, "North America": 0.25}


@dataclass(frozen=True)
class SubscriptionData:
    """Container for the generated tables."""

    accounts: pd.DataFrame
    snapshots: pd.DataFrame


def _months() -> list[pd.Period]:
    return list(pd.period_range(START, END, freq="M"))


def seat_price(plan: str, month: pd.Period) -> float:
    """Price per seat for a plan in a given month (Starter rose in April 2025)."""
    if plan == "Starter" and month >= PRICE_RISE_MONTH:
        return STARTER_PRICE_AFTER_RISE
    return PLANS[plan][2]


def generate(n_accounts: int = 2500, seed: int = 42) -> SubscriptionData:
    """Generate a reproducible subscription book.

    Args:
        n_accounts: number of accounts to create across the 24 signup months.
        seed: random seed; the same seed always gives identical tables.
    """
    rng = np.random.default_rng(seed)
    months = _months()
    # Signups grow ~3% a month, as for a scaling business.
    weights = np.array([1.03**i for i in range(len(months))])
    signup_idx = rng.choice(len(months), size=n_accounts, p=weights / weights.sum())

    plan_names = list(PLANS)
    plans = rng.choice(plan_names, size=n_accounts, p=[PLANS[p][0] for p in plan_names])
    channel_names = list(CHANNELS)
    channels = rng.choice(channel_names, size=n_accounts, p=[CHANNELS[c][0] for c in channel_names])
    regions = rng.choice(list(REGIONS), size=n_accounts, p=list(REGIONS.values()))

    account_rows: list[dict] = []
    snap_rows: list[dict] = []
    for i in range(n_accounts):
        plan, channel = str(plans[i]), str(channels[i])
        _, (lo, hi), _, base_hazard, annual_share = PLANS[plan]
        billing = "Annual" if rng.random() < annual_share else "Monthly"
        onboard_p = 0.75 if channel in ("Outbound", "Partner") else 0.55
        onboarded = bool(rng.random() < onboard_p)
        seats = int(rng.integers(lo, hi))
        hazard = base_hazard * CHANNELS[channel][1] * (1.0 if onboarded else 1.9)

        start = signup_idx[i]
        churn_month: pd.Period | None = None
        for age, month in enumerate(months[start:]):
            snap_rows.append(
                {
                    "account_id": f"ACC-{i + 1:05d}",
                    "month": month.to_timestamp(),
                    "plan": plan,
                    "seats": seats,
                    "mrr": round(seats * seat_price(plan, month), 2),
                }
            )
            if month == END:
                break
            # Decide whether the account is still here next month.
            h = hazard * (1.6 if age < 3 else 1.0)
            if plan == "Starter" and PRICE_RISE_MONTH <= month < PRICE_RISE_MONTH + 3:
                h *= 1.8
            if billing == "Annual":
                p_leave = 1 - (1 - h * 0.55) ** 12 if (age + 1) % 12 == 0 else 0.0
            else:
                p_leave = h
            if rng.random() < p_leave:
                churn_month = month + 1
                break
            # Seat changes for those who stay.
            u = rng.random()
            if u < 0.06:
                seats = seats + max(1, int(round(seats * rng.uniform(0.1, 0.35))))
            elif u < 0.09:
                seats = max(1, seats - max(1, int(round(seats * rng.uniform(0.1, 0.25)))))

        account_rows.append(
            {
                "account_id": f"ACC-{i + 1:05d}",
                "signup_month": months[start].to_timestamp(),
                "plan": plan,
                "billing": billing,
                "channel": channel,
                "region": str(regions[i]),
                "onboarding_completed": onboarded,
                "churn_month": churn_month.to_timestamp() if churn_month is not None else pd.NaT,
            }
        )

    accounts = pd.DataFrame(account_rows)
    snapshots = pd.DataFrame(snap_rows)
    return SubscriptionData(accounts=accounts, snapshots=snapshots)
