"""Three ways to answer "how many collisions did the schemes prevent?"

before_after     collisions after, against collisions before. What most council reports do.
comparison       the same, allowing for the trend at untreated sites.
empirical_bayes  against what each treated site should have expected, given its traffic, layout,
                 the trend and its own record, with that record pulled towards what is normal.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from .config import BEFORE_YEARS
from .model import SafetyModel, fit, posterior_risk

Z = 1.959964
METHODS = ("before_after", "comparison", "empirical_bayes")
ALL = "All schemes"


@dataclass(frozen=True)
class Effect:
    """A ratio of collisions with the scheme to collisions without it. 0.8 means 20% fewer."""

    ratio: float
    low: float
    high: float
    observed: float
    expected: float
    sites: int

    def covers(self, truth: float) -> bool:
        return self.low <= truth <= self.high


def effect(observed: float, expected: float, relative_variance: float, sites: int) -> Effect:
    """Ratio and 95% interval. The relative variance is that of the expected number divided by its
    square. The observed count adds its own Poisson part."""
    if expected <= 0:
        raise ValueError("no collisions were expected, so there is nothing to compare with")
    # Hauer's correction: a ratio with an uncertain denominator is too high on average.
    ratio = (observed / expected) / (1 + relative_variance)
    spread = np.exp(Z * np.sqrt(1 / max(observed, 0.5) + relative_variance))
    return Effect(ratio, ratio / spread, ratio * spread, observed, expected, sites)


def untreated_model(panel: pd.DataFrame) -> SafetyModel:
    return fit(panel[panel["phase"].isin(["none", "before"])])


def site_table(panel: pd.DataFrame, model: SafetyModel) -> pd.DataFrame:
    """One row per treated site: collisions before and after, and what the model expected."""
    treated = panel[panel["phase"] != "none"].copy()
    treated["predicted"] = model.predict(treated)
    earlier = treated["phase"] == "before"
    recent = treated["year"] >= treated["works_year"] - BEFORE_YEARS
    before = treated[earlier & recent].groupby("site_id")
    # The hidden risk uses every earlier year, not only the three the council looked at.
    history = treated[earlier].groupby("site_id")
    after = treated[treated["phase"] == "after"].groupby("site_id")
    out = treated.groupby("site_id")[["scheme", "works_year"]].first()
    out["before"], out["before_years"] = before["collisions"].sum(), before.size()
    out["after"], out["after_years"] = after["collisions"].sum(), after.size()
    out["history"] = history["collisions"].sum()
    out["history_predicted"] = history["predicted"].sum()
    out["after_predicted"] = after["predicted"].sum()
    risk, variance = posterior_risk(
        out["history"].to_numpy(float), out["history_predicted"].to_numpy(float), model.alpha
    )
    out["risk"] = risk
    out["expected_after"] = out["after_predicted"] * risk
    out["expected_variance"] = out["after_predicted"] ** 2 * variance
    return out


def comparison_totals(panel: pd.DataFrame, works_year: int) -> tuple[float, float]:
    """Collisions at untreated sites over the same windows."""
    none = panel[panel["phase"] == "none"]
    before = none["year"].between(works_year - BEFORE_YEARS, works_year - 1)
    after = none["year"] > works_year
    return float(none.loc[before, "collisions"].sum()), float(none.loc[after, "collisions"].sum())


def estimate(sites: pd.DataFrame, panel: pd.DataFrame, method: str) -> Effect:
    observed = float(sites["after"].sum())
    if method == "before_after":
        expected = float((sites["before"] * sites["after_years"] / sites["before_years"]).sum())
        return effect(observed, expected, 1 / max(sites["before"].sum(), 0.5), len(sites))
    if method == "comparison":
        expected, variance = 0.0, 0.0
        for wave, group in sites.groupby("works_year"):
            before, after = comparison_totals(panel, int(wave))
            own = max(float(group["before"].sum()), 0.5)
            part = own * after / before
            expected += part
            variance += part**2 * (1 / own + 1 / before + 1 / after)
        return effect(observed, expected, variance / expected**2, len(sites))
    if method == "empirical_bayes":
        expected = float(sites["expected_after"].sum())
        variance = float(sites["expected_variance"].sum())
        return effect(observed, expected, variance / expected**2, len(sites))
    raise ValueError(f"unknown method: {method}")


def all_methods(panel: pd.DataFrame, model: SafetyModel | None = None) -> pd.DataFrame:
    """Every method, for all schemes together and for each type."""
    sites = site_table(panel, model or untreated_model(panel))
    rows = []
    for name, group in [(ALL, sites), *sites.groupby("scheme")]:
        for method in METHODS:
            rows.append(
                {"scheme": name, "method": method, **asdict(estimate(group, panel, method))}
            )
    return pd.DataFrame(rows)


def pretend_treated(panel: pd.DataFrame, works_year: int, top: int) -> pd.DataFrame:
    """Untreated sites only, with the worst of them marked as if a scheme was built."""
    none = panel[panel["phase"] == "none"].copy()
    window = none["year"].between(works_year - BEFORE_YEARS, works_year - 1)
    recent = none[window].groupby("site_id")["collisions"].sum()
    worst = recent.sort_values(ascending=False, kind="stable").index[:top]
    chosen = none["site_id"].isin(worst)
    none.loc[chosen, "works_year"] = float(works_year)
    none.loc[chosen, "scheme"] = "Placebo"
    none.loc[chosen & (none["year"] < works_year), "phase"] = "before"
    none.loc[chosen & (none["year"] == works_year), "phase"] = "works"
    none.loc[chosen & (none["year"] > works_year), "phase"] = "after"
    return none


def placebo(panel: pd.DataFrame, works_year: int, top: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Nothing was built at these sites, so an honest method must find no effect.

    Returns each method's estimate, and the average collisions per year at the chosen sites and at
    the rest.
    """
    pretend = pretend_treated(panel, works_year, top)
    results = all_methods(pretend)
    chosen = pretend["scheme"].eq("Placebo")
    yearly = pd.DataFrame(
        {
            "worst": pretend[chosen].groupby("year")["collisions"].mean(),
            "rest": pretend[~chosen].groupby("year")["collisions"].mean(),
        }
    )
    return results[results["scheme"] == ALL].reset_index(drop=True), yearly
