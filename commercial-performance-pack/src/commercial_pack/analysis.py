"""Cleaning, currency conversion and variance analysis for the monthly pack."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from commercial_pack.data import BUDGET_FX, TERRITORIES, Dataset

KEYS = ["year", "month", "territory", "brand", "pack"]


@dataclass(frozen=True)
class Issue:
    check: str
    rows: int
    action: str


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[Issue]]:
    """Fix what can be fixed safely, flag the rest, and log every change."""
    df = raw.copy()
    issues: list[Issue] = []

    bad_case = df["territory"] != df["territory"].str.upper()
    if bad_case.any():
        df.loc[bad_case, "territory"] = df.loc[bad_case, "territory"].str.upper()
    issues.append(Issue("Territory codes in the wrong case", int(bad_case.sum()), "converted to upper case"))

    unknown = ~df["territory"].isin(TERRITORIES)
    issues.append(Issue("Unknown territory codes", int(unknown.sum()), "excluded and sent back to sales ops"))
    df = df[~unknown]

    dupes = df.duplicated(keep="first")
    issues.append(Issue("Exact duplicate rows", int(dupes.sum()), "removed (double export)"))
    df = df[~dupes]

    returns = df["units"] < 0
    issues.append(Issue("Negative units (returns)", int(returns.sum()), "kept: returns reduce sales"))

    # After cleaning, several rows for one key can only be a sale plus a return: combine them.
    df = df.groupby(KEYS + ["currency"], as_index=False).agg(units=("units", "sum"), sales_local=("sales_local", "sum"))
    df["net_price"] = df["sales_local"] / df["units"].where(df["units"] != 0)
    return df, issues


def prepare(ds: Dataset, month: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[Issue]]:
    """Clean actuals and put actuals, budget and prior year on the same basis, year to date."""
    actuals, issues = clean(ds.actuals)
    fx = ds.fx
    act = actuals.merge(fx, on=["year", "month"], how="left")
    eur = act["currency"] == "EUR"
    act["sales_gbp"] = act["sales_local"] * act["actual_gbp_per_eur"].where(eur, 1.0)
    act["sales_gbp_cc"] = act["sales_local"] * act["budget_gbp_per_eur"].where(eur, 1.0)  # constant currency
    bud = ds.budget.copy()
    beur = bud["currency"] == "EUR"
    bud["sales_gbp"] = bud["sales_local"] * pd.Series(BUDGET_FX, index=bud.index).where(beur, 1.0)
    py = ds.prior_year.copy()
    peur = py["currency"] == "EUR"
    py["sales_gbp"] = py["sales_local"] * pd.Series(BUDGET_FX, index=py.index).where(peur, 1.0)
    ytd = lambda d: d[d["month"] <= month]  # noqa: E731
    return ytd(act), ytd(bud), ytd(py), issues


def summary(act: pd.DataFrame, bud: pd.DataFrame, py: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Actual vs budget vs prior year, in GBP, grouped by `by`."""
    a = act.groupby(by)["sales_gbp"].sum().rename("actual")
    b = bud.groupby(by)["sales_gbp"].sum().rename("budget")
    p = py.groupby(by)["sales_gbp"].sum().rename("prior_year")
    t = pd.concat([a, b, p], axis=1).fillna(0)
    t["vs_budget"] = t["actual"] - t["budget"]
    t["pct_budget"] = t["actual"] / t["budget"]
    t["growth_py"] = t["actual"] / t["prior_year"] - 1
    t["rag"] = t["pct_budget"].map(rag)
    return t


def rag(pct: float) -> str:
    """Green at or above budget, amber within 5% below it, red further below."""
    if pct >= 1:
        return "Green"
    if pct >= 0.95:
        return "Amber"
    return "Red"


def bridge(act: pd.DataFrame, bud: pd.DataFrame, by: list[str] | None = None) -> pd.DataFrame:
    """Budget-to-actual sales bridge in GBP: volume, mix, price and FX effects.

    Within each brand (and each group in `by`), at pack level, in constant currency (budget FX):
      volume = (actual units - budget units) x budget average price
      mix    = sum over packs of budget price x (actual units - actual total units x budget pack share)
      price  = sum over packs of (actual price - budget price) x actual units
    and FX = actual sales at actual rates - actual sales at budget rates.
    The four effects add up exactly to actual - budget.
    """
    by = list(by or [])
    group = by + ["brand"]
    a = act.groupby(group + ["pack"]).agg(
        units=("units", "sum"), sales_cc=("sales_gbp_cc", "sum"), sales=("sales_gbp", "sum")
    )
    b = bud.groupby(group + ["pack"]).agg(units=("units", "sum"), sales=("sales_gbp", "sum"))
    j = a.merge(b, left_index=True, right_index=True, how="outer", suffixes=("_a", "_b")).fillna(0)
    j["price_b"] = j["sales_b"] / j["units_b"].where(j["units_b"] != 0)
    j["price_a"] = j["sales_cc"] / j["units_a"].where(j["units_a"] != 0)
    tot = j.groupby(level=group)[["units_a", "units_b", "sales_b"]].transform("sum")
    j["share_b"] = j["units_b"] / tot["units_b"]
    j["volume"] = j["share_b"] * (tot["units_a"] - tot["units_b"]) * j["price_b"]
    j["mix"] = j["price_b"] * (j["units_a"] - tot["units_a"] * j["share_b"])
    j["price"] = ((j["price_a"] - j["price_b"]) * j["units_a"]).fillna(0)
    j["fx"] = j["sales_a"] - j["sales_cc"]
    out = j.groupby(level=group)[["sales_b", "volume", "mix", "price", "fx", "sales_a"]].sum()
    out = out.rename(columns={"sales_b": "budget", "sales_a": "actual"})
    out["check"] = out["budget"] + out[["volume", "mix", "price", "fx"]].sum(axis=1) - out["actual"]
    return out


def headline(act: pd.DataFrame, bud: pd.DataFrame, py: pd.DataFrame) -> dict[str, float]:
    a, b, p = act["sales_gbp"].sum(), bud["sales_gbp"].sum(), py["sales_gbp"].sum()
    return {"actual": a, "budget": b, "prior_year": p, "vs_budget": a - b, "pct_budget": a / b, "growth_py": a / p - 1}
