"""What each type of scheme was worth, over ten years, at a 3.5% discount rate."""

from __future__ import annotations

import pandas as pd

from .config import RECORDING_CHANGE, Money
from .evaluate import ALL


def annuity(money: Money) -> float:
    """Today's value of one pound a year, received at the end of each year."""
    return (1 - (1 + money.discount) ** -money.life_years) / money.discount


def collision_value(collisions: pd.DataFrame, money: Money) -> float:
    """Average value of preventing one collision, using the mix since recording improved."""
    recent = collisions[collisions["year"] >= RECORDING_CHANGE]
    mix = recent["severity"].value_counts(normalize=True)
    worth = {"Fatal": money.fatal, "Serious": money.serious, "Slight": money.slight}
    return float(sum(mix.get(name, 0.0) * value for name, value in worth.items()))


def value_for_money(
    results: pd.DataFrame, schemes: pd.DataFrame, sites: pd.DataFrame, value: float, money: Money
) -> pd.DataFrame:
    """Benefit for each pound spent, by scheme type and method, with the 95% range of the effect."""
    years = sites.groupby("scheme")["after_years"].sum()
    costs = schemes.groupby("scheme")[["capital_cost", "yearly_cost"]].sum()
    factor = annuity(money)
    rows = []
    for row in results[results["scheme"] != ALL].itertuples():
        capital, yearly = costs.loc[row.scheme]
        cost = capital + yearly * factor
        # Collisions a year, over all sites of this type, had nothing been built.
        without = row.expected / years[row.scheme] * row.sites
        benefit = {
            name: without * (1 - ratio) * value * factor
            for name, ratio in (("bcr", row.ratio), ("bcr_low", row.high), ("bcr_high", row.low))
        }
        rows.append(
            {
                "scheme": row.scheme,
                "method": row.method,
                "sites": row.sites,
                "cost": cost,
                "prevented_per_year": without * (1 - row.ratio),
                "net_benefit": benefit["bcr"] - cost,
                **{name: amount / cost for name, amount in benefit.items()},
            }
        )
    return pd.DataFrame(rows)
