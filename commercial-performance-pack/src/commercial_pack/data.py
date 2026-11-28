"""Synthetic sales, budget and FX data for a fictional pharma company's UK & Ireland business.

Everything here is invented. The generator plants the stories an analyst should find, so the tests can
check that the pack finds them:

- Brand N (neurology) beats budget on volume, mostly in the South West and London.
- Brand I (immunology) misses budget in Scotland, where reimbursement came later than planned.
- Brand B (bone health) sells more of its smaller, cheaper pack than budgeted: an adverse mix effect.
- Ireland is invoiced in euros. A 6% list price cut from July and a weaker euro both hit sterling results.

It also plants the data problems a real CRM/ERP export has, so the checks have something to catch:
two duplicated rows, one territory code typed in lower case, and one row with negative units (a return).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

TERRITORIES = {
    "LDN": ("London", "England"),
    "SE": ("South East", "England"),
    "SW": ("South West", "England"),
    "EOE": ("East of England", "England"),
    "MID": ("Midlands", "England"),
    "NW": ("North West", "England"),
    "NEY": ("North East and Yorkshire", "England"),
    "SCO": ("Scotland", "Scotland"),
    "WAL": ("Wales", "Wales"),
    "NI": ("Northern Ireland", "Northern Ireland"),
    "IRL": ("Ireland", "Ireland"),
}

# brand -> pack -> (budget net price in local currency per pack, budget share of the brand's packs)
PACKS = {
    "Brand N": {"N 100mg x56": (118.0, 0.55), "N 200mg x56": (176.0, 0.45)},
    "Brand I": {"I 40mg pen x2": (640.0, 1.0)},
    "Brand B": {"B 70mg x4": (22.0, 0.30), "B 70mg x12": (60.0, 0.70)},
}

# Monthly budget units per territory for each brand, before seasonality (relative territory sizes).
SIZE = {
    "LDN": 1.30,
    "SE": 1.25,
    "SW": 0.85,
    "EOE": 0.95,
    "MID": 1.20,
    "NW": 1.05,
    "NEY": 1.10,
    "SCO": 0.80,
    "WAL": 0.45,
    "NI": 0.30,
    "IRL": 0.55,
}
BASE_UNITS = {"Brand N": 900, "Brand I": 160, "Brand B": 1400}

BUDGET_FX = 0.85  # GBP per EUR assumed in the budget
ACTUAL_FX = {
    1: 0.845,
    2: 0.842,
    3: 0.838,
    4: 0.851,
    5: 0.846,
    6: 0.853,
    7: 0.861,
    8: 0.866,
    9: 0.869,
    10: 0.872,
    11: 0.874,
    12: 0.876,
}
# Note: GBP per EUR *rising* means the euro is worth more pounds; in this scenario the euro strengthens
# slightly, so FX is favourable, while the July price cut is adverse. Both are separated in the bridge.


@dataclass(frozen=True)
class Dataset:
    actuals: pd.DataFrame  # raw export, with its problems
    budget: pd.DataFrame
    prior_year: pd.DataFrame
    fx: pd.DataFrame


def _season(month: int) -> float:
    return 1 + 0.06 * np.cos((month - 1) / 12 * 2 * np.pi) - (0.08 if month == 8 else 0)


def generate(year: int = 2025, last_month: int = 10, seed: int = 7) -> Dataset:
    rng = np.random.default_rng(seed)
    bud, act, py = [], [], []
    for terr, size in SIZE.items():
        currency = "EUR" if terr == "IRL" else "GBP"
        for brand, packs in PACKS.items():
            for month in range(1, 13):
                units_bud = BASE_UNITS[brand] * size * _season(month) * (1 + 0.015 * (month - 1))
                for pack, (price, share) in packs.items():
                    bud.append((year, month, terr, brand, pack, currency, round(units_bud * share), price))
                    # prior year: same shape, 12% lower volume, 2% lower price
                    py.append(
                        (year - 1, month, terr, brand, pack, currency, round(units_bud * share * 0.88), price * 0.98)
                    )
                if month > last_month:
                    continue
                vol = 1 + rng.normal(0, 0.03)
                if brand == "Brand N":
                    vol *= 1.10 + (0.12 if terr in ("SW", "LDN") else 0)
                if brand == "Brand I" and terr == "SCO":
                    vol *= 0.55 if month <= 6 else 0.85  # reimbursement later than planned
                for pack, (price, share) in packs.items():
                    s = share
                    if brand == "Brand B":
                        s = 0.42 if pack.endswith("x4") else 0.58  # mix shifts to the small pack
                    p = price * (1 + rng.normal(0, 0.004))
                    if terr == "IRL" and month >= 7:
                        p *= 0.94  # HSE list price reduction
                    act.append((year, month, terr, brand, pack, currency, round(units_bud * s * vol), round(p, 2)))

    cols = ["year", "month", "territory", "brand", "pack", "currency", "units", "net_price"]
    actuals = pd.DataFrame(act, columns=cols)
    actuals["sales_local"] = (actuals["units"] * actuals["net_price"]).round(2)

    # Plant export problems.
    dupes = actuals.sample(2, random_state=seed)
    actuals = pd.concat([actuals, dupes], ignore_index=True)
    actuals.loc[actuals.sample(1, random_state=seed + 1).index, "territory"] = "nw"
    ret = actuals.iloc[[5]].copy()
    ret["units"] = -12
    ret["sales_local"] = ret["units"] * ret["net_price"]
    actuals = pd.concat([actuals, ret], ignore_index=True)

    budget = pd.DataFrame(bud, columns=cols)
    budget["sales_local"] = budget["units"] * budget["net_price"]
    prior = pd.DataFrame(py, columns=cols)
    prior["year"] = year - 1
    prior["sales_local"] = prior["units"] * prior["net_price"]
    fx = pd.DataFrame(
        {
            "year": year,
            "month": list(ACTUAL_FX),
            "actual_gbp_per_eur": list(ACTUAL_FX.values()),
            "budget_gbp_per_eur": BUDGET_FX,
        }
    )
    return Dataset(actuals, budget, prior, fx)
